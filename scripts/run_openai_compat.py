#!/usr/bin/env python3
"""Zero-dependency OpenAI-compatible parallel runner for DeepSeek, Kimi (Moonshot), OpenAI, OpenRouter & custom APIs.

Bridges `scripts/export_panel.py` directly to any OpenAI-compatible chat-completions
endpoint using Python stdlib only (`urllib.request` + `ThreadPoolExecutor`), preserving:
  - Isolated one-shot per-reviewer execution (zero cross-talk),
  - Bounded local file context inlining (`.tex`, `.py`, `.md`, `.bib`, optional PDF text extraction),
  - Strict JSON extraction (`<think>` stripping, code-fence recovery, required-key schema check + retries),
  - Fail-closed offline guards (never allows headless API runs to fake `searched_live` or `executed_passed`),
  - Automatic fail-closed gate evaluation via `export_panel.py` with manifest completeness checking.

Usage:
    # One-command Stage 1A audit on DeepSeek Reasoner:
    export DEEPSEEK_API_KEY=...
    python scripts/run_openai_compat.py run --provider deepseek \
        --workflow review --stage stage1a \
        --report reports/manuscript.tex --extra-files src/ \
        --out-dir .audit_stage1a

    # Standalone Manuscript & SI Clarity Audit on Kimi (Moonshot AI):
    export MOONSHOT_API_KEY=...
    python scripts/run_openai_compat.py run --provider kimi \
        --workflow clarity --main-files reports/manuscript.tex \
        --si-files reports/supplement.tex --bib-files reports/refs.bib \
        --out-dir .audit_clarity

    # Stage 1B anchored to Stage 1A results + supplied prior-art brief (or Kimi $web_search):
    python scripts/run_openai_compat.py run --provider kimi --enable-kimi-web-search \
        --workflow review --stage stage1b --report reports/manuscript.tex \
        --stage1a-ledger .audit_stage1a/results --out-dir .audit_stage1b

    # Or run any pre-exported manifest.json directly:
    python scripts/run_openai_compat.py run-manifest --provider deepseek \
        --manifest .audit_prompts/manifest.json --out-dir .audit_results
"""

import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import export_panel  # noqa: E402

PROVIDERS = {
    "deepseek": {
        "base_url": "https://api.deepseek.com/v1",
        "api_key_envs": ("DEEPSEEK_API_KEY",),
        "default_model": "deepseek-reasoner",
        "fast_model": "deepseek-chat",
        "supports_vision": False,
        "supports_kimi_web_search": False,
        "omit_temperature_models": ("deepseek-reasoner",),
    },
    "kimi": {
        "base_url": "https://api.moonshot.ai/v1",
        "api_key_envs": ("MOONSHOT_API_KEY", "KIMI_API_KEY"),
        "default_model": "kimi-k2-thinking",
        "fast_model": "kimi-k2-0905-preview",
        "supports_vision": False,
        "supports_kimi_web_search": True,
        "omit_temperature_models": (),
    },
    "kimi-cn": {
        "base_url": "https://api.moonshot.cn/v1",
        "api_key_envs": ("MOONSHOT_API_KEY", "KIMI_API_KEY"),
        "default_model": "kimi-k2-thinking",
        "fast_model": "kimi-k2-0905-preview",
        "supports_vision": False,
        "supports_kimi_web_search": True,
        "omit_temperature_models": (),
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "api_key_envs": ("OPENAI_API_KEY",),
        "default_model": "gpt-5",
        "fast_model": "gpt-5-mini",
        "supports_vision": True,
        "supports_kimi_web_search": False,
        "omit_temperature_models": ("o1", "o3", "o4-mini"),
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "api_key_envs": ("OPENROUTER_API_KEY",),
        "default_model": "deepseek/deepseek-r1",
        "fast_model": "deepseek/deepseek-chat",
        "supports_vision": False,
        "supports_kimi_web_search": False,
        "omit_temperature_models": (),
    },
    "custom": {
        "base_url": "",
        "api_key_envs": ("OPENAI_API_KEY",),
        "default_model": "",
        "fast_model": "",
        "supports_vision": False,
        "supports_kimi_web_search": False,
        "omit_temperature_models": (),
    },
}

TEXT_EXTENSIONS = {
    ".tex", ".sty", ".cls", ".bib", ".md", ".txt", ".rst", ".csv", ".tsv",
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".log", ".blg",
    ".py", ".sh", ".bash", ".zsh", ".ps1", ".slurm", ".sbatch",
    ".c", ".h", ".cc", ".cpp", ".hpp", ".rs", ".jl", ".r", ".m", ".f90", ".cu",
}
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules", ".venv", "venv", "dist", "build"}
RE_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
RE_JSON_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _extract_pdf_text(pdf_path: Path) -> tuple[str | None, str | None]:
    """Best-effort text extraction from PDF using optional local libraries/tools."""
    try:
        import fitz  # type: ignore
        doc = fitz.open(str(pdf_path))
        pages = [f"--- Page {i + 1} ---\n{page.get_text('text')}" for i, page in enumerate(doc)]
        doc.close()
        return "\n".join(pages), "pymupdf"
    except Exception:
        pass
    try:
        from pypdf import PdfReader  # type: ignore
        reader = PdfReader(str(pdf_path))
        pages = [f"--- Page {i + 1} ---\n{p.extract_text() or ''}" for i, p in enumerate(reader.pages)]
        return "\n".join(pages), "pypdf"
    except Exception:
        pass
    try:
        proc = subprocess.run(
            ["pdftotext", str(pdf_path), "-"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout, "pdftotext"
    except Exception:
        pass
    return None, None


def collect_inline_context(
    args_dict: dict,
    base_dir: Path | None = None,
    max_file_chars: int = 80000,
    max_total_chars: int = 260000,
    extract_pdf: bool = True,
) -> tuple[str, list[str]]:
    """Read text/code/LaTeX files referenced in manifest args for headless API calls."""
    root = base_dir or Path.cwd()
    path_keys = (
        "report",
        "main_files",
        "si_files",
        "bib_files",
        "figure_files",
        "table_files",
        "extra_files",
        "idea_files",
        "reader_report",
    )
    raw_entries = []
    for key in path_keys:
        val = args_dict.get(key)
        if isinstance(val, str) and val.strip():
            raw_entries.append(val.strip())
        elif isinstance(val, list):
            for item in val:
                if isinstance(item, str) and item.strip():
                    raw_entries.append(item.strip())

    # Deduplicate resolved paths in stable order
    files_to_read: list[tuple[str, Path]] = []
    seen: set[Path] = set()
    warnings: list[str] = []

    for entry in raw_entries:
        p = Path(entry)
        if not p.is_absolute():
            p = (root / p).resolve()
        if not p.exists():
            warnings.append(f"Referenced input not found for inlining: {entry}")
            continue
        if p.is_dir():
            for child in sorted(p.rglob("*")):
                if any(part in SKIP_DIRS for part in child.parts):
                    continue
                if child.is_file() and child.suffix.lower() in TEXT_EXTENSIONS:
                    rc = child.resolve()
                    if rc not in seen:
                        seen.add(rc)
                        try:
                            rel_label = str(rc.relative_to(root.resolve())).replace("\\", "/")
                        except ValueError:
                            rel_label = str(rc)
                        files_to_read.append((rel_label, rc))
        elif p.is_file():
            rp = p.resolve()
            if rp not in seen:
                seen.add(rp)
                files_to_read.append((entry, rp))

    blocks = []
    total_chars = 0
    for label, fp in files_to_read:
        if total_chars >= max_total_chars:
            warnings.append(f"Inline context budget ({max_total_chars} chars) reached; skipped remaining file: {label}")
            continue
        suf = fp.suffix.lower()
        content = None
        if suf == ".pdf":
            if extract_pdf:
                pdf_txt, backend = _extract_pdf_text(fp)
                if pdf_txt:
                    content = f"[Text extracted from PDF via {backend}; visual figure/layout geometry NOT rendered]\n{pdf_txt}"
                    warnings.append(f"PDF '{label}' inlined as extracted text ({backend}); visual layout not rendered.")
                else:
                    warnings.append(f"PDF '{label}' skipped (no pymupdf/pypdf/pdftotext available).")
                    continue
            else:
                warnings.append(f"PDF '{label}' skipped (--no-extract-pdf).")
                continue
        elif suf in {".png", ".jpg", ".jpeg", ".webp", ".npz", ".npy", ".zip", ".qpy", ".pyc"}:
            warnings.append(f"Binary file '{label}' cannot be inlined in text-only API mode.")
            continue
        else:
            try:
                raw_bytes = fp.read_bytes()
                if b"\x00" in raw_bytes[:2048]:
                    warnings.append(f"Binary file '{label}' skipped.")
                    continue
                content = raw_bytes.decode("utf-8", errors="replace")
            except Exception as exc:
                warnings.append(f"Failed reading '{label}': {exc}")
                continue

        remaining = max_total_chars - total_chars
        cap = min(max_file_chars, remaining)
        if len(content) > cap:
            content = content[:cap] + f"\n... [TRUNCATED at {cap} of {len(content)} chars]"
            warnings.append(f"File '{label}' truncated to {cap} chars.")
        block = f"<FILE path=\"{label}\">\n{content}\n</FILE>"
        blocks.append(block)
        total_chars += len(block)

    if not blocks:
        return "", warnings
    header = (
        "INLINED WORKSPACE FILES (provided directly because this headless OpenAI-compatible runner "
        "has no interactive file-read tool; cite exact paths/lines from these files):\n\n"
    )
    return header + "\n\n".join(blocks), warnings


def extract_json_object(raw_text: str) -> dict:
    """Extract a JSON object from raw model output (stripping <think> blocks and code fences)."""
    cleaned = RE_THINK_BLOCK.sub("", raw_text or "").strip()
    if not cleaned:
        raise ValueError("Empty response content after stripping reasoning tags.")

    # 1. Direct parse
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # 2. Markdown ```json ... ``` fence
    m = RE_JSON_FENCE.search(cleaned)
    if m:
        try:
            parsed = json.loads(m.group(1))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    # 3. Balanced outermost brace scan
    start = cleaned.find("{")
    if start != -1:
        depth = 0
        in_str = False
        esc = False
        for idx in range(start, len(cleaned)):
            ch = cleaned[idx]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    candidate = cleaned[start : idx + 1]
                    parsed = json.loads(candidate)
                    if isinstance(parsed, dict):
                        return parsed
                    break

    raise ValueError("Could not parse a valid JSON object from model output.")


def validate_against_schema(obj: dict, schema: dict) -> list[str]:
    """Lightweight stdlib schema validation checking required keys and top-level types/enums."""
    errors = []
    if not isinstance(obj, dict):
        return ["Top-level JSON must be an object."]
    required = schema.get("required") or []
    props = schema.get("properties") or {}
    for key in required:
        if key not in obj:
            errors.append(f"Missing required top-level key: '{key}'")
    for key, spec in props.items():
        if key not in obj or not isinstance(spec, dict):
            continue
        val = obj[key]
        expected_type = spec.get("type")
        if expected_type == "integer" and (isinstance(val, bool) or not isinstance(val, int)):
            errors.append(f"Field '{key}' must be integer, got {type(val).__name__}")
        elif expected_type == "boolean" and not isinstance(val, bool):
            errors.append(f"Field '{key}' must be boolean, got {type(val).__name__}")
        elif expected_type == "array" and not isinstance(val, list):
            errors.append(f"Field '{key}' must be array, got {type(val).__name__}")
        elif expected_type == "object" and not isinstance(val, dict):
            errors.append(f"Field '{key}' must be object, got {type(val).__name__}")
        elif expected_type == "string" and not isinstance(val, str):
            errors.append(f"Field '{key}' must be string, got {type(val).__name__}")
        enum_vals = spec.get("enum")
        if enum_vals and val not in enum_vals:
            errors.append(f"Field '{key}'={val!r} not in allowed enum {enum_vals}")
    return errors


def _default_http_chat(
    endpoint: str,
    api_key: str,
    payload: dict,
    timeout: int = 300,
    extra_headers: dict | None = None,
) -> dict:
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    if extra_headers:
        headers.update(extra_headers)
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:1000]
        raise RuntimeError(f"HTTP {exc.code} from {endpoint}: {err_body}") from exc


def _resolve_provider(provider: str, base_url: str, model: str, api_key_env: str, dry_run: bool) -> dict:
    cfg = dict(PROVIDERS[provider])
    eff_base = (base_url or cfg["base_url"]).rstrip("/")
    if not eff_base and not dry_run:
        raise ValueError("Provider 'custom' requires --base-url.")
    eff_model = model or cfg["default_model"]
    if not eff_model and not dry_run:
        raise ValueError(f"Provider '{provider}' requires --model.")

    api_key = ""
    env_candidates = (api_key_env,) if api_key_env else cfg["api_key_envs"]
    for env_name in env_candidates:
        if env_name and os.environ.get(env_name):
            api_key = os.environ[env_name].strip()
            break
    if not api_key:
        if dry_run:
            api_key = "DRY_RUN_KEY"
        elif provider == "custom":
            api_key = "EMPTY"
        else:
            joined = " or ".join(env_candidates)
            raise RuntimeError(f"Missing API key environment variable: set {joined}")

    return {
        "provider": provider,
        "endpoint": f"{eff_base}/chat/completions" if eff_base else "",
        "model": eff_model,
        "fast_model": cfg.get("fast_model") or eff_model,
        "api_key": api_key,
        "supports_vision": cfg.get("supports_vision", False),
        "supports_kimi_web_search": cfg.get("supports_kimi_web_search", False),
        "omit_temperature_models": cfg.get("omit_temperature_models", ()),
    }


def _build_runtime_constraints(agent_meta: dict, has_prior_art_brief: bool, enable_kimi_web_search: bool) -> str:
    notes = [
        "HEADLESS API EXECUTION RULES:",
        "- Return ONLY a single valid JSON object matching the required JSON Schema below (no markdown prose outside JSON, no `finish` tool call).",
    ]
    if agent_meta.get("requires_read_only_shell"):
        notes.append(
            "- SHELL UNAVAILABLE IN HEADLESS API MODE: You do NOT have shell execution access. "
            "Set `execution_status` to `\"blocked_by_permission\"` and list the exact `< 10 s` `--smoke` / `pytest` "
            "commands for the Main Agent to run locally — NEVER fabricate passed test runs."
        )
    if agent_meta.get("requires_web_search"):
        if enable_kimi_web_search:
            notes.append(
                "- LIVE WEB SEARCH ENABLED: Use the `$web_search` tool to run 2-4 targeted recent arXiv/journal queries, "
                "set `live_search_status` to `\"searched_live\"` only if search succeeded, and cite ONLY verified URLs/IDs."
            )
        elif has_prior_art_brief:
            notes.append(
                "- OFFLINE PRIOR-ART MODE: No live web search tool is attached; rely strictly on the supplied `prior_art_summary` "
                "and manuscript bibliography, and set `live_search_status` to `\"used_supplied_brief\"` (NEVER `\"searched_live\"`)."
            )
        else:
            notes.append(
                "- OFFLINE SEARCH BLOCKED: No live web search tool and no `prior_art_summary` were provided. "
                "You MUST set `live_search_status` to `\"blocked_or_offline\"` (NEVER `\"searched_live\"`) and NEVER invent citations."
            )
    if agent_meta.get("forbid_web_search"):
        notes.append("- STRICT OFFLINE STUDENT AUDIT: Do NOT call any web search tools.")
    return "\n".join(notes)


def _post_enforce_guards(obj: dict, agent_meta: dict, has_prior_art_brief: bool, live_search_enabled: bool) -> dict:
    """Fail-closed post-guards mirroring Antigravity's offline sandbox protections."""
    if not isinstance(obj, dict):
        return obj
    if agent_meta.get("requires_read_only_shell") and obj.get("execution_status") == "executed_passed":
        obj["execution_status"] = "blocked_by_permission"
    if agent_meta.get("requires_web_search") and not live_search_enabled:
        if obj.get("live_search_status") == "searched_live":
            obj["live_search_status"] = "used_supplied_brief" if has_prior_art_brief else "blocked_or_offline"
    return obj


def _call_chat_with_tools(
    provider_cfg: dict,
    model_name: str,
    messages: list[dict],
    use_json_mode: bool,
    enable_kimi_web_search: bool,
    temperature: float | None,
    max_tokens: int,
    timeout: int,
    http_fn=_default_http_chat,
) -> str:
    payload: dict = {
        "model": model_name,
        "messages": list(messages),
        "max_tokens": max_tokens,
    }
    omit_temp = any(model_name.startswith(pref) for pref in provider_cfg.get("omit_temperature_models", ()))
    if temperature is not None and not omit_temp:
        payload["temperature"] = temperature
    if use_json_mode and not enable_kimi_web_search:
        payload["response_format"] = {"type": "json_object"}
    if enable_kimi_web_search:
        payload["tools"] = [{"type": "builtin_function", "function": {"name": "$web_search"}}]

    max_tool_turns = 6 if enable_kimi_web_search else 1
    for _ in range(max_tool_turns):
        try:
            resp = http_fn(provider_cfg["endpoint"], provider_cfg["api_key"], payload, timeout=timeout)
        except RuntimeError as exc:
            # Graceful fallback if a reasoning endpoint rejects `response_format` or `temperature`
            msg_low = str(exc).lower()
            retried = False
            if "response_format" in payload and ("response_format" in msg_low or "json_object" in msg_low):
                payload.pop("response_format", None)
                retried = True
            if "temperature" in payload and "temperature" in msg_low:
                payload.pop("temperature", None)
                retried = True
            if retried:
                resp = http_fn(provider_cfg["endpoint"], provider_cfg["api_key"], payload, timeout=timeout)
            else:
                raise

        choices = resp.get("choices") or []
        if not choices:
            raise RuntimeError(f"API response contained no choices: {str(resp)[:400]}")
        choice = choices[0]
        message = choice.get("message") or {}
        finish_reason = choice.get("finish_reason", "")
        tool_calls = message.get("tool_calls") or []

        if enable_kimi_web_search and finish_reason == "tool_calls" and tool_calls:
            payload["messages"].append(message)
            for tc in tool_calls:
                fn_args = (tc.get("function") or {}).get("arguments", "{}")
                payload["messages"].append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.get("id", ""),
                        "name": (tc.get("function") or {}).get("name", "$web_search"),
                        "content": fn_args if isinstance(fn_args, str) else json.dumps(fn_args),
                    }
                )
            continue

        content = message.get("content") or ""
        if not content.strip() and message.get("reasoning_content"):
            content = str(message["reasoning_content"])
        return content

    raise RuntimeError("Exceeded max web-search tool turns without final assistant JSON.")


def run_single_agent(
    agent_meta: dict,
    prompt_dir: Path,
    out_dir: Path,
    provider_cfg: dict,
    inline_context: str,
    has_prior_art_brief: bool,
    enable_kimi_web_search: bool,
    temperature: float | None,
    max_tokens: int,
    retries: int,
    timeout: int,
    dry_run: bool = False,
    http_fn=_default_http_chat,
) -> dict:
    """Execute one exported agent against an OpenAI-compatible API with schema validation + retries."""
    prompt_path = prompt_dir / agent_meta["prompt_file"]
    schema_path = prompt_dir / agent_meta["schema_file"]
    prompt_text = prompt_path.read_text(encoding="utf-8")
    schema = json.loads(schema_path.read_text(encoding="utf-8"))

    # Use fast_model for advisory skimmer if recommended_model == "flash"
    model_name = (
        provider_cfg["fast_model"]
        if agent_meta.get("recommended_model") == "flash"
        else provider_cfg["model"]
    )
    use_kimi_search = bool(
        enable_kimi_web_search
        and provider_cfg.get("supports_kimi_web_search")
        and agent_meta.get("requires_web_search")
        and not agent_meta.get("forbid_web_search")
    )

    runtime_notes = _build_runtime_constraints(agent_meta, has_prior_art_brief, use_kimi_search)
    system_prompt = (
        f"You are executing role '{agent_meta['role']}' (id='{agent_meta['id']}').\n"
        f"{runtime_notes}\n\n"
        f"REQUIRED JSON SCHEMA:\n```json\n{json.dumps(schema, indent=2)}\n```"
    )
    user_prompt = prompt_text
    if inline_context:
        user_prompt = f"{prompt_text}\n\n{inline_context}"

    stem = Path(agent_meta["prompt_file"]).name.replace(".prompt.md", "")
    out_file = out_dir / f"{stem}.json"

    if dry_run:
        return {
            "id": agent_meta["id"],
            "status": "dry_run",
            "model": model_name,
            "prompt_chars": len(system_prompt) + len(user_prompt),
            "kimi_web_search": use_kimi_search,
            "output_file": str(out_file),
        }

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    last_err = None
    t0 = time.monotonic()
    for attempt in range(retries + 1):
        raw_content = ""
        try:
            raw_content = _call_chat_with_tools(
                provider_cfg=provider_cfg,
                model_name=model_name,
                messages=messages,
                use_json_mode=True,
                enable_kimi_web_search=use_kimi_search,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=timeout,
                http_fn=http_fn,
            )
            obj = extract_json_object(raw_content)
            schema_errs = validate_against_schema(obj, schema)
            if schema_errs:
                raise ValueError("Schema validation failed: " + "; ".join(schema_errs))
            obj = _post_enforce_guards(obj, agent_meta, has_prior_art_brief, use_kimi_search)
            atomic_write_text(out_file, json.dumps(obj, indent=2) + "\n")
            return {
                "id": agent_meta["id"],
                "status": "ok",
                "model": model_name,
                "attempts": attempt + 1,
                "elapsed_s": round(time.monotonic() - t0, 2),
                "output_file": str(out_file),
                "result": obj,
            }
        except Exception as exc:
            last_err = str(exc)
            if attempt < retries and raw_content:
                # Preserve strict user/assistant/user alternation required by reasoning endpoints (e.g. deepseek-reasoner)
                messages.append({"role": "assistant", "content": raw_content[:2000]})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"Your previous output failed strict JSON schema validation ({last_err}). "
                            "Reply ONLY with a corrected, valid JSON object containing every required key."
                        ),
                    }
                )

    return {
        "id": agent_meta["id"],
        "status": "failed",
        "model": model_name,
        "attempts": retries + 1,
        "elapsed_s": round(time.monotonic() - t0, 2),
        "error": last_err,
        "output_file": str(out_file),
    }


def execute_manifest(
    manifest_path: Path,
    out_dir: Path,
    provider_cfg: dict,
    base_dir: Path | None = None,
    inline_files: bool = True,
    extract_pdf: bool = True,
    max_file_chars: int = 80000,
    max_total_chars: int = 260000,
    enable_kimi_web_search: bool = False,
    temperature: float | None = 0.0,
    max_tokens: int = 8192,
    retries: int = 2,
    concurrency: int = 4,
    timeout: int = 300,
    dry_run: bool = False,
    http_fn=_default_http_chat,
) -> dict:
    """Run all agents in manifest.json in parallel and evaluate the fail-closed gate."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    prompt_dir = manifest_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    args_dict = manifest.get("args") or {}
    has_prior_art_brief = bool(str(args_dict.get("prior_art_summary") or "").strip())

    inline_context = ""
    inline_warnings: list[str] = []
    if inline_files:
        inline_context, inline_warnings = collect_inline_context(
            args_dict,
            base_dir=base_dir or Path.cwd(),
            max_file_chars=max_file_chars,
            max_total_chars=max_total_chars,
            extract_pdf=extract_pdf,
        )

    capability_warnings = list(inline_warnings)
    for ag in manifest.get("agents") or []:
        if ag.get("requires_vision") and not provider_cfg.get("supports_vision"):
            capability_warnings.append(
                f"Agent '{ag['id']}' expects rendered PDF/image vision, but provider '{provider_cfg['provider']}' is text-only."
            )
        if ag.get("requires_read_only_shell"):
            capability_warnings.append(
                f"Agent '{ag['id']}' requires read-only shell execution; headless runner enforces execution_status='blocked_by_permission' (run --smoke/pytest locally)."
            )
        if ag.get("requires_web_search") and not has_prior_art_brief and not (
            enable_kimi_web_search and provider_cfg.get("supports_kimi_web_search")
        ):
            capability_warnings.append(
                f"Agent '{ag['id']}' requires live web search; no prior_art_summary or web search enabled -> fail-closed 'blocked_or_offline'."
            )

    agents = manifest.get("agents") or []
    agent_runs = []
    workers = max(1, min(concurrency, len(agents) or 1))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [
            pool.submit(
                run_single_agent,
                ag,
                prompt_dir,
                out_dir,
                provider_cfg,
                inline_context,
                has_prior_art_brief,
                enable_kimi_web_search,
                temperature,
                max_tokens,
                retries,
                timeout,
                dry_run,
                http_fn,
            )
            for ag in agents
        ]
        for fut in futs:
            agent_runs.append(fut.result())

    gate = None
    if not dry_run:
        loaded, malformed = export_panel._load_results_dir(out_dir)
        wf = manifest.get("workflow", "review")
        mode = manifest.get("mode", "review")
        if wf == "clarity":
            gate = export_panel.evaluate_clarity_gate(loaded, mode=mode, manifest=manifest, malformed_files=malformed)
        elif wf == "screen":
            track = str(args_dict.get("track") or "numerical_algorithm")
            if track == "auto":
                track = "numerical_algorithm"
            gate = export_panel.evaluate_screen_gate(loaded, track=track, manifest=manifest, malformed_files=malformed)
        else:
            stage = str(manifest.get("stage") or args_dict.get("stage") or "stage0")
            gate = export_panel.evaluate_gate(stage, loaded, mode=mode, manifest=manifest, malformed_files=malformed)
        atomic_write_text(out_dir / "gate_result.json", json.dumps(gate, indent=2) + "\n")

    summary = {
        "provider": provider_cfg["provider"],
        "model": provider_cfg["model"],
        "workflow": manifest.get("workflow"),
        "stage": manifest.get("stage"),
        "mode": manifest.get("mode", "review"),
        "dry_run": dry_run,
        "capability_warnings": capability_warnings,
        "agent_runs": [
            {k: v for k, v in r.items() if k != "result"} for r in agent_runs
        ],
        "gate": gate,
    }
    atomic_write_text(out_dir / "run_summary.json", json.dumps(summary, indent=2) + "\n")
    return summary


def _add_provider_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--provider", choices=tuple(PROVIDERS.keys()), required=True)
    p.add_argument("--model", default="", help="Model override (uses provider preset default if omitted)")
    p.add_argument("--base-url", default="", help="API base URL override (required for --provider custom)")
    p.add_argument("--api-key-env", default="", help="Environment variable name holding the API key")
    p.add_argument("--temperature", type=float, default=0.0, help="Sampling temperature (auto-omitted for deepseek-reasoner/o1/o3)")
    p.add_argument("--max-tokens", type=int, default=8192)
    p.add_argument("--retries", type=int, default=2, help="Corrective JSON/schema retries per agent")
    p.add_argument("--concurrency", type=int, default=4, help="Max parallel API requests")
    p.add_argument("--timeout", type=int, default=300, help="Per-request HTTP timeout in seconds")
    p.add_argument("--no-inline-files", action="store_true", help="Disable automatic text inlining of manifest files")
    p.add_argument("--no-extract-pdf", action="store_true", help="Disable best-effort PDF text extraction")
    p.add_argument("--max-file-chars", type=int, default=80000)
    p.add_argument("--max-total-chars", type=int, default=260000)
    p.add_argument("--enable-kimi-web-search", action="store_true", help="Enable Moonshot built-in $web_search tool on kimi/kimi-cn")
    p.add_argument("--dry-run", action="store_true", help="Export and validate payloads without sending API requests")
    p.add_argument("--no-fail-exit", action="store_true", help="Always exit 0 even when the fail-closed gate blocks")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Zero-dependency OpenAI-compatible runner (DeepSeek, Kimi/Moonshot, OpenAI, OpenRouter, custom)"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_rm = sub.add_parser("run-manifest", help="Run all agents in an exported manifest.json and evaluate gate")
    p_rm.add_argument("--manifest", required=True, help="Path to manifest.json from export_panel.py")
    p_rm.add_argument("--out-dir", required=True, help="Directory to write per-agent JSON outputs + gate_result.json")
    _add_provider_args(p_rm)

    p_run = sub.add_parser("run", help="One-command export -> parallel API execution -> fail-closed gate")
    p_run.add_argument("--workflow", choices=("review", "screen", "loop", "clarity"), required=True)
    p_run.add_argument("--out-dir", required=True, help="Run directory (writes prompts/ and results/)")
    p_run.add_argument("--stage", default="stage1a")
    p_run.add_argument("--mode", default="review", choices=("review", "recheck"))
    p_run.add_argument("--report", nargs="*", default=[])
    p_run.add_argument("--extra-files", nargs="*", default=[])
    p_run.add_argument("--reader-report", nargs="*", default=[])
    p_run.add_argument("--main-files", nargs="*", default=[])
    p_run.add_argument("--si-files", nargs="*", default=[])
    p_run.add_argument("--bib-files", nargs="*", default=[])
    p_run.add_argument("--figure-files", nargs="*", default=[])
    p_run.add_argument("--reviewers", nargs="*", default=[])
    p_run.add_argument("--stage1a-ledger", default="")
    p_run.add_argument("--prior-art-summary", default="")
    p_run.add_argument("--candidate-pivots", default="")
    p_run.add_argument("--track", default="auto")
    p_run.add_argument("--idea", default="")
    p_run.add_argument("--idea-files", nargs="*", default=[])
    p_run.add_argument("--problem-space", default="")
    p_run.add_argument("--cutoff-year", type=int, default=None)
    p_run.add_argument("--domain", default="")
    p_run.add_argument("--target-venue", default="")
    p_run.add_argument("--args-json", default="")
    _add_provider_args(p_run)

    args = parser.parse_args()
    provider_cfg = _resolve_provider(args.provider, args.base_url, args.model, args.api_key_env, args.dry_run)

    if args.command == "run-manifest":
        manifest_path = Path(args.manifest).resolve()
        results_dir = Path(args.out_dir).resolve()
    else:
        run_root = Path(args.out_dir).resolve()
        prompts_dir = run_root / "prompts"
        results_dir = run_root / "results"
        payload: dict = {}
        if args.args_json:
            payload.update(json.loads(Path(args.args_json).read_text(encoding="utf-8")))
        if args.workflow == "review":
            payload.setdefault("stage", args.stage)
            payload.setdefault("mode", args.mode)
            if args.report:
                payload["report"] = args.report
            if args.extra_files:
                payload["extra_files"] = args.extra_files
            if args.reader_report:
                payload["reader_report"] = args.reader_report
            if args.reviewers:
                payload["reviewers"] = export_panel._parse_reviewers_arg(args.reviewers)
            if args.stage1a_ledger:
                txt = export_panel.extract_stage1a_ledger(args.stage1a_ledger)
                if txt:
                    payload["stage1a_ledger"] = txt
        elif args.workflow == "clarity":
            payload.setdefault("mode", args.mode)
            if args.report:
                payload["report"] = args.report
            if args.main_files:
                payload["main_files"] = args.main_files
            if args.si_files:
                payload["si_files"] = args.si_files
            if args.bib_files:
                payload["bib_files"] = args.bib_files
            if args.figure_files:
                payload["figure_files"] = args.figure_files
            if args.reviewers:
                payload["passes"] = export_panel._parse_reviewers_arg(args.reviewers)
        elif args.workflow == "loop":
            payload.setdefault("track", "numerical_algorithm" if args.track == "auto" else args.track)
            if args.problem_space:
                payload["problem_space"] = args.problem_space
        else:
            payload.setdefault("track", args.track)
            if args.idea:
                payload["idea"] = args.idea
            if args.idea_files:
                payload["idea_files"] = args.idea_files

        if args.prior_art_summary:
            pa_p = Path(args.prior_art_summary)
            payload["prior_art_summary"] = (
                pa_p.read_text(encoding="utf-8", errors="replace").strip()
                if pa_p.is_file()
                else args.prior_art_summary
            )
        if args.candidate_pivots:
            payload["candidate_pivots"] = export_panel._load_candidate_pivots(args.candidate_pivots)
            payload["skip_pivot_red_team"] = False
        if args.cutoff_year is not None:
            payload["cutoff_year"] = args.cutoff_year
        if args.domain:
            payload["domain"] = args.domain
        if args.target_venue:
            payload["target_venue"] = args.target_venue

        export_panel.export_prompts(args.workflow, payload, prompts_dir)
        manifest_path = prompts_dir / "manifest.json"

    summary = execute_manifest(
        manifest_path=manifest_path,
        out_dir=results_dir,
        provider_cfg=provider_cfg,
        base_dir=Path.cwd(),
        inline_files=not args.no_inline_files,
        extract_pdf=not args.no_extract_pdf,
        max_file_chars=args.max_file_chars,
        max_total_chars=args.max_total_chars,
        enable_kimi_web_search=args.enable_kimi_web_search,
        temperature=args.temperature,
        max_tokens=args.max_tokens,
        retries=args.retries,
        concurrency=args.concurrency,
        timeout=args.timeout,
        dry_run=args.dry_run,
    )
    print(json.dumps(summary, indent=2))
    if args.dry_run or args.no_fail_exit:
        return 0
    gate = summary.get("gate") or {}
    return 0 if gate.get("ready_to_advance") else 2


if __name__ == "__main__":
    raise SystemExit(main())
