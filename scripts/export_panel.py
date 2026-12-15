#!/usr/bin/env python3
"""Cross-host pure-Python CLI bridge for Claude Code, OpenAI Codex, DeepSeek, Kimi, and custom harnesses.

Runs the exact prompt builders, JSON schemas, 0-token pre-flight linter, cross-domain
overlay isolation, and fail-closed gates from `screen_idea.py` / `review_panel.py` /
`run_idea_loop.py` / `clarity_audit.py` without requiring Antigravity's `run_workflow`
runtime (zero external dependencies).

Usage:
    # 1. Export per-reviewer prompts + JSON schemas for any workflow/stage
    python scripts/export_panel.py export --workflow review --stage stage1a \
        --report reports/manuscript.tex --extra-files src/ --out-dir .audit_prompts

    # Chain Stage 1B anchored to real Stage 1A Savings-Origin results:
    python scripts/export_panel.py export --workflow review --stage stage1b \
        --report reports/manuscript.tex --stage1a-ledger .stage1a_results \
        --prior-art-summary prior_art.md --out-dir .stage1b_prompts

    # Standalone dual-pass Manuscript & SI Clarity Audit:
    python scripts/export_panel.py export --workflow clarity \
        --main-files reports/manuscript.tex --si-files reports/supplement.tex \
        --bib-files reports/refs.bib --out-dir .clarity_prompts

    python scripts/export_panel.py export --workflow screen --track numerical_algorithm \
        --idea "Adaptive importance sampling for ..." --out-dir .screen_prompts

    # 2. Evaluate the fail-closed gate on collected JSON outputs (with manifest completeness check)
    python scripts/export_panel.py gate --workflow review --stage stage1a \
        --manifest .audit_prompts/manifest.json --results-dir .audit_results

    python scripts/export_panel.py gate --workflow clarity \
        --manifest .clarity_prompts/manifest.json --results-dir .clarity_results
"""

import argparse
import asyncio
import io
import json
import re
import sys
from contextlib import redirect_stdout
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCREEN_SCRIPT = REPO_ROOT / "idea-novelty-screen" / "scripts" / "screen_idea.py"
REVIEW_SCRIPT = REPO_ROOT / "scientific-report-review" / "scripts" / "review_panel.py"
LOOP_SCRIPT = REPO_ROOT / "idea-falsification-loop" / "scripts" / "run_idea_loop.py"
CLARITY_SCRIPT = REPO_ROOT / "manuscript-clarity-audit" / "scripts" / "clarity_audit.py"

ADVISORY_REVIEWERS = {"average_reader", "student_reviewer"}
VISION_SUFFIXES = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (text or "agent").lower()).strip("_")[:48]


def _extract_id(prompt: str, role: str) -> str:
    m = re.search(r"(?:reviewer_id|scout_id|pass_id)='([^']+)'", prompt or "")
    if m:
        return m.group(1)
    if "Idea Generator" in (role or ""):
        return "idea_generator"
    if "Pivot Red-Team" in (role or ""):
        return "pivot_red_team"
    return _slug(role)


def _has_vision_files(args_dict: dict) -> bool:
    keys = ("report", "reader_report", "main_files", "si_files", "figure_files", "extra_files")
    for k in keys:
        val = args_dict.get(k)
        items = [val] if isinstance(val, str) else (val if isinstance(val, list) else [])
        for item in items:
            if isinstance(item, str) and Path(item).suffix.lower() in VISION_SUFFIXES:
                return True
    return False


def format_stage1a_ledger_from_review(rev: dict) -> str:
    """Format a `savings_origin_auditor` JSON dict into a compact Stage 1B anchor brief."""
    if not isinstance(rev, dict):
        return ""
    verdict = rev.get("overall_ledger_verdict", "UNKNOWN")
    p0 = rev.get("p0_count", 0)
    p01 = rev.get("p0_p1_count", 0)
    rows = [r for r in (rev.get("savings_origin_ledger") or []) if isinstance(r, dict)]
    lines = [
        "VERIFIED STAGE 1A SAVINGS-ORIGIN LEDGER (`savings_origin_auditor` — anchor Stage 1B novelty & venue-bar strictly to NET SURVIVING GAINS):",
        f"- overall_ledger_verdict: {verdict} (p0_count={p0}, p0_p1_count={p01})",
    ]
    for idx, row in enumerate(rows, 1):
        claim = str(row.get("claim", "")).strip()
        surv = row.get("residual_survival", "UNKNOWN")
        disc = row.get("disclosed_and_scoped", False)
        ob = row.get("origin_buckets") or {}
        b2 = ob.get("bucket2_compromise_class", "")
        b3 = ob.get("bucket3_ledger_class", "")
        paid = str(row.get("paid_or_compromised_budget", "")).strip()
        lines.append(
            f"  {idx}. [{surv} | disclosed={disc} | B2={b2} | B3={b3}] {claim}"
            + (f" — Paid/compromised: {paid}" if paid else "")
        )
    summary = str(rev.get("summary", "")).strip()
    if summary:
        lines.append(f"- Summary: {summary[:900]}")
    return "\n".join(lines)


def extract_stage1a_ledger(source: str | Path) -> str:
    """Load Stage 1A Savings-Origin anchor text from a results dir, JSON file, text file, or raw string."""
    if not source:
        return ""
    p = Path(source)
    if p.is_dir():
        for fp in sorted(p.glob("*.json")):
            try:
                obj = json.loads(fp.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(obj, dict) and (
                obj.get("reviewer_id") == "savings_origin_auditor" or "savings_origin_ledger" in obj
            ):
                return format_stage1a_ledger_from_review(obj)
            if isinstance(obj, dict) and isinstance(obj.get("reviews"), list):
                for rev in obj["reviews"]:
                    if isinstance(rev, dict) and rev.get("reviewer_id") == "savings_origin_auditor":
                        return format_stage1a_ledger_from_review(rev)
        return ""
    if p.is_file():
        raw = p.read_text(encoding="utf-8", errors="replace")
        if p.suffix.lower() == ".json":
            try:
                obj = json.loads(raw)
                if isinstance(obj, dict) and (
                    obj.get("reviewer_id") == "savings_origin_auditor" or "savings_origin_ledger" in obj
                ):
                    return format_stage1a_ledger_from_review(obj)
                if isinstance(obj, dict) and isinstance(obj.get("reviews"), list):
                    for rev in obj["reviews"]:
                        if isinstance(rev, dict) and rev.get("reviewer_id") == "savings_origin_auditor":
                            return format_stage1a_ledger_from_review(rev)
            except Exception:
                pass
        return raw.strip()
    return str(source).strip()


def _load_candidate_pivots(source: str | Path) -> list:
    p = Path(source)
    if not p.is_file():
        raise FileNotFoundError(f"candidate_pivots file not found: {source}")
    obj = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        if isinstance(obj.get("candidate_pivots"), list):
            return obj["candidate_pivots"]
        if isinstance(obj.get("pivot_options"), list):
            return obj["pivot_options"]
        for key in ("reviews", "results"):
            if isinstance(obj.get(key), list):
                for item in obj[key]:
                    if isinstance(item, dict):
                        piv = item.get("candidate_pivots") or item.get("pivot_options")
                        if isinstance(piv, list) and piv:
                            return piv
    return []


def export_prompts(workflow: str, args_dict: dict, out_dir: Path, cwd: Path | None = None) -> dict:
    """Execute workflow script with a prompt-capturing shim (zero LLM calls)."""
    script_map = {
        "screen": SCREEN_SCRIPT,
        "review": REVIEW_SCRIPT,
        "loop": LOOP_SCRIPT,
        "clarity": CLARITY_SCRIPT,
    }
    if workflow not in script_map:
        raise ValueError(f"Unsupported workflow '{workflow}'. Choose from: {sorted(script_map)}")
    script_path = script_map[workflow]
    if not script_path.is_file():
        raise FileNotFoundError(f"Workflow script not found: {script_path}")

    # Skip Phase 2 Pivot Red-Team during dry export unless caller supplied candidate_pivots explicitly
    export_args = dict(args_dict)
    if workflow == "loop":
        export_args["max_rounds"] = 1
        export_args["run_day1_pilot"] = False
    elif workflow in ("review", "screen"):
        export_args.setdefault("skip_pivot_red_team", True)

    has_vision = _has_vision_files(export_args)

    src = script_path.read_text(encoding="utf-8")
    indented = "\n".join("    " + line for line in src.splitlines())
    wrapped = "async def _workflow_main():\n" + indented + "\n"
    code_obj = compile(wrapped, str(script_path), "exec")

    captured = []
    logs = []

    def _log(*parts):
        logs.append(" ".join(str(p) for p in parts))

    def _phase(name):
        logs.append(f"[PHASE] {name}")

    def _agent(prompt=None, schema=None, role=None, type_name="self", workspace="inherit", model=None):
        async def _coro():
            aid = _extract_id(prompt or "", role or "")
            is_loop_downstream = (workflow == "loop") and (aid != "idea_generator")
            if not is_loop_downstream:
                req_vision = has_vision and aid in (
                    "average_reader",
                    "clarity_main_auditor",
                    "clarity_si_auditor",
                    "figures_refs_format",
                )
                captured.append(
                    {
                        "id": aid,
                        "role": role or aid,
                        "agent_type": type_name,
                        "model": model or "inherit",
                        "advisory": aid in ADVISORY_REVIEWERS,
                        "requires_shell": aid == "code_math_auditor",
                        "requires_web_search": aid in (
                            "novelty_strategist",
                            "literature_novelty_strategist",
                            "pivot_red_team",
                        )
                        and type_name != "research",
                        "forbid_web_search": aid == "student_reviewer",
                        "requires_vision": req_vision,
                        "prompt": prompt or "",
                        "schema": schema or {},
                    }
                )
            # Minimal stub payload satisfying downstream gate aggregation during export
            stub = {"summary": "exported", "findings": [], "key_risks": [], "fatal_blocker_count": 0}
            if aid == "idea_generator":
                return {
                    "idea_title": "Exported Round Idea",
                    "core_mechanism": "stub",
                    "exact_claim": "stub",
                    "why_cheap_baseline_fails": "stub",
                    "day1_falsification_test": "stub",
                    "non_overlap_attestation": "stub",
                    "pitch_markdown": "Exported pitch stub",
                }
            if aid == "pivot_red_team":
                return {
                    "live_search_status": "searched_live" if type_name != "research" else "used_supplied_brief",
                    "pivot_audit": [],
                    "design_space_constraints": [],
                    "summary": "exported",
                }
            if workflow == "clarity":
                return {
                    "pass_id": aid,
                    "pass_role": role or aid,
                    "verdict": "PASS_CLEAN",
                    "what_is_already_clear": [],
                    "highest_priority_summary": [],
                    "highest_priority_count": 0,
                    "findings": [],
                    "remaining_highest_priority_count": 0,
                    "prior_issue_assessments": [],
                    "new_regressions": [],
                }
            if workflow in ("screen", "loop"):
                stub.update({"scout_id": aid, "scout_role": role or aid})
                if aid == "literature_novelty_strategist":
                    stub.update({
                        "live_search_status": "searched_live",
                        "novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR",
                        "pivot_options": [],
                    })
            else:
                stub.update({"reviewer_id": aid, "reviewer_role": role or aid})
                if aid == "code_math_auditor":
                    stub.update({
                        "stage0_verdict": "ALIGNED_FAIL_LOUD",
                        "p0_p1_count": 0,
                        "stage0_closed": True,
                        "execution_status": "no_runnable_targets",
                    })
                elif aid == "baseline_killer":
                    stub.update({
                        "baseline_verdict": "SOLID_BASELINE",
                        "p0_count": 0,
                        "p0_p1_count": 0,
                        "stage1a_closed": True,
                    })
                elif aid == "theory_mechanism_critic":
                    stub.update({
                        "theory_verdict": "SOUND_WITHIN_SCOPE",
                        "p0_count": 0,
                        "p0_p1_count": 0,
                    })
                elif aid == "savings_origin_auditor":
                    stub.update({
                        "savings_origin_ledger": [],
                        "overall_ledger_verdict": "CLEAN_CONSERVED",
                        "p0_count": 0,
                        "p0_p1_count": 0,
                    })
                elif aid == "novelty_strategist":
                    stub.update({
                        "live_search_status": "searched_live",
                        "novelty_assessment": {"novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR"},
                        "candidate_pivots": [],
                    })
                elif aid == "reproducibility_code":
                    stub.update({"reproducibility_rating": "sufficient"})
                elif aid in ("clarity_main_auditor", "clarity_si_auditor"):
                    stub.update({
                        "clarity_verdict": "PASS_CLEAN",
                        "highest_priority_count": 0,
                        "remaining_highest_priority_count": 0,
                        "prior_issue_assessments": [],
                        "new_regressions": [],
                    })
            return stub

        return _coro()

    async def _parallel(items, fn):
        return await asyncio.gather(*(fn(item) for item in items))

    ns = {
        "__file__": str(script_path),
        "args": export_args,
        "log": _log,
        "phase": _phase,
        "agent": _agent,
        "parallel": _parallel,
    }
    prev_cwd = Path.cwd()
    try:
        if cwd is not None:
            import os
            os.chdir(cwd)
        exec(code_obj, ns)
        buf = io.StringIO()
        with redirect_stdout(buf):
            asyncio.run(ns["_workflow_main"]())
    finally:
        import os
        os.chdir(prev_cwd)

    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_agents = []
    for idx, item in enumerate(captured, 1):
        stem = f"{idx:02d}_{_slug(item['id'])}"
        if "PASS 1/2" in item["prompt"]:
            stem += "_pass1_main_only"
        elif "PASS 2/2" in item["prompt"]:
            stem += "_pass2_main_si"
        prompt_file = out_dir / f"{stem}.prompt.md"
        schema_file = out_dir / f"{stem}.schema.json"
        prompt_file.write_text(item["prompt"], encoding="utf-8")
        schema_file.write_text(json.dumps(item["schema"], indent=2), encoding="utf-8")
        req_fields = list((item["schema"] or {}).get("required") or [])
        manifest_agents.append(
            {
                "index": idx,
                "id": item["id"],
                "role": item["role"],
                "recommended_model": item["model"],
                "advisory": bool(item.get("advisory", False)),
                "requires_read_only_shell": bool(item["requires_shell"]),
                "requires_web_search": bool(item["requires_web_search"]),
                "forbid_web_search": bool(item.get("forbid_web_search", False)),
                "requires_vision": bool(item.get("requires_vision", False)),
                "required_fields": req_fields,
                "prompt_file": prompt_file.name,
                "schema_file": schema_file.name,
            }
        )

    manifest = {
        "workflow": workflow,
        "stage": export_args.get("stage"),
        "mode": export_args.get("mode", "review"),
        "args": export_args,
        "logs": logs,
        "agent_count": len(manifest_agents),
        "agents": manifest_agents,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def _check_manifest_completeness(
    manifest: dict | None,
    present_ids: set[str],
    malformed_files: list[str] | None = None,
    ignore_advisory: bool = True,
) -> list[str]:
    """Fail-closed check ensuring every expected non-advisory agent produced valid JSON."""
    missing_or_failed = []
    if manifest and isinstance(manifest.get("agents"), list):
        for ag in manifest["agents"]:
            if not isinstance(ag, dict):
                continue
            aid = str(ag.get("id", "")).strip()
            if not aid:
                continue
            if ignore_advisory and (ag.get("advisory") or aid in ADVISORY_REVIEWERS):
                continue
            if aid not in present_ids:
                missing_or_failed.append(aid)
    for bad in (malformed_files or []):
        missing_or_failed.append(f"malformed:{bad}")
    return missing_or_failed


def evaluate_clarity_gate(
    passes: list[dict],
    mode: str = "review",
    manifest: dict | None = None,
    malformed_files: list[str] | None = None,
) -> dict:
    """Deterministic fail-closed gate for standalone `manuscript-clarity-audit`."""
    present_ids = {
        str(p.get("pass_id") or p.get("reviewer_id") or "").strip()
        for p in passes
        if isinstance(p, dict)
    }
    failed_passes = _check_manifest_completeness(
        manifest, present_ids, malformed_files=malformed_files, ignore_advisory=False
    )
    blocking = []
    total_hp = 0
    total_blocking = 0
    total_advisory = 0
    unresolved_prior = 0
    verdicts = []

    for res in passes:
        if not isinstance(res, dict):
            failed_passes.append("non_dict_output")
            continue
        pid = str(res.get("pass_id") or res.get("reviewer_id") or "unknown").strip()
        v = res.get("verdict") or res.get("clarity_verdict") or ""
        if v not in ("PASS_CLEAN", "MINOR_CLARITY_POLISH", "REVISION_REQUIRED"):
            failed_passes.append(f"{pid}:invalid_verdict")
            continue
        verdicts.append(v)

        if mode == "review":
            f_list = [f for f in (res.get("findings") or []) if isinstance(f, dict)]
            hp_items = sum(1 for f in f_list if f.get("priority") == "highest_priority")
            blk_items = sum(
                1
                for f in f_list
                if f.get("priority") == "highest_priority" or f.get("action_tag") in ("Fix", "Author check")
            )
            adv_items = sum(
                1
                for f in f_list
                if f.get("priority") != "highest_priority" and f.get("action_tag") == "Clarity"
            )
            declared_hp = int(res.get("highest_priority_count") or 0)
            pass_hp = max(declared_hp, hp_items)
            pass_blk = max(pass_hp, blk_items)
            total_hp += pass_hp
            total_blocking += pass_blk
            total_advisory += adv_items
            if v == "REVISION_REQUIRED":
                blocking.append(f"{pid}:REVISION_REQUIRED")
        else:
            priors = [p for p in (res.get("prior_issue_assessments") or []) if isinstance(p, dict)]
            open_p = sum(
                1 for p in priors if p.get("status") in ("not_addressed", "partially_addressed", "unclear")
            )
            regs = [f for f in (res.get("new_regressions") or []) if isinstance(f, dict)]
            reg_hp = sum(1 for f in regs if f.get("priority") == "highest_priority")
            reg_blk = sum(
                1
                for f in regs
                if f.get("priority") == "highest_priority" or f.get("action_tag") in ("Fix", "Author check")
            )
            reg_adv = sum(
                1
                for f in regs
                if f.get("priority") != "highest_priority" and f.get("action_tag") == "Clarity"
            )
            declared_rem = int(res.get("remaining_highest_priority_count") or 0)
            unresolved_prior += open_p
            total_hp += max(declared_rem, reg_hp)
            total_blocking += max(declared_rem, reg_blk + open_p)
            total_advisory += reg_adv
            if open_p > 0:
                blocking.append(f"{pid}:unresolved_prior={open_p}")
            if v == "REVISION_REQUIRED":
                blocking.append(f"{pid}:REVISION_REQUIRED")

    if failed_passes:
        overall = "AUDIT_INCOMPLETE"
        blocking.insert(0, f"AUDIT_INCOMPLETE:failed_or_missing_passes={failed_passes}")
    elif total_blocking > 0 or "REVISION_REQUIRED" in verdicts:
        overall = "REVISION_REQUIRED"
        if total_blocking > 0:
            blocking.insert(0, f"total_blocking_count={total_blocking}")
    elif total_advisory > 0 or "MINOR_CLARITY_POLISH" in verdicts:
        overall = "MINOR_CLARITY_POLISH"
    else:
        overall = "PASS_CLEAN"

    return {
        "workflow": "clarity",
        "mode": mode,
        "passes_evaluated": sorted(present_ids - {""}),
        "failed_passes": failed_passes,
        "overall_verdict": overall,
        "total_highest_priority_count": total_hp,
        "total_blocking_count": total_blocking,
        "total_advisory_count": total_advisory,
        "unresolved_prior_count": unresolved_prior,
        "blocking_reasons": blocking,
        "ready_before_main_verification": overall in ("PASS_CLEAN", "MINOR_CLARITY_POLISH"),
        "ready_to_advance": overall in ("PASS_CLEAN", "MINOR_CLARITY_POLISH"),
    }


def evaluate_screen_gate(
    results: list[dict],
    track: str = "numerical_algorithm",
    manifest: dict | None = None,
    malformed_files: list[str] | None = None,
) -> dict:
    """Deterministic fail-closed gate for `idea-novelty-screen` (Kill-Card mode)."""
    present_ids = {
        str(r.get("scout_id") or r.get("reviewer_id") or "").strip()
        for r in results
        if isinstance(r, dict)
    }
    missing = _check_manifest_completeness(
        manifest, present_ids, malformed_files=malformed_files, ignore_advisory=False
    )
    scouts = [r for r in results if isinstance(r, dict) and r.get("scout_id")]
    prt = next((r for r in results if isinstance(r, dict) and "pivot_audit" in r), None)
    lit = next((r for r in scouts if r.get("scout_id") == "literature_novelty_strategist"), {})

    total_fatal = sum(int(r.get("fatal_blocker_count") or 0) for r in scouts)
    nov_verdict = lit.get("novelty_verdict", "not_evaluated")
    live_status = lit.get("live_search_status", "not_evaluated")
    p2_status = prt.get("live_search_status", "not_evaluated") if prt is not None else "not_run"
    novelty_is_hard = track != "engineering_portfolio"
    search_req = live_status in ("blocked_or_offline", "not_evaluated") or p2_status == "blocked_or_offline"

    blocking = []
    if missing:
        recommendation = "AUDIT_INCOMPLETE"
        blocking.append(f"AUDIT_INCOMPLETE:missing_or_failed_scouts={missing}")
    elif total_fatal >= 2 or (novelty_is_hard and nov_verdict == "LIKELY_SCOOPED_OR_SUBSUMED"):
        recommendation = "KILL_OR_REFRAME"
        blocking.append(f"screen_killed (fatal_blockers={total_fatal}, novelty={nov_verdict})")
    elif total_fatal == 1 or (novelty_is_hard and nov_verdict == "BORDERLINE_NEEDS_SHARPER_WEDGE"):
        recommendation = "PIVOT_BEFORE_CODING"
        blocking.append(f"screen_pivot_required (fatal_blockers={total_fatal}, novelty={nov_verdict})")
    elif novelty_is_hard and live_status in ("blocked_or_offline", "not_evaluated"):
        recommendation = "NEEDS_LIVE_SEARCH_VERIFICATION"
        blocking.append(f"live_search_status={live_status}")
    else:
        recommendation = "PROCEED_TO_PROTOTYPE"

    pivot_rows = (prt or {}).get("pivot_audit") or []
    pivot_counts = {
        "audited": len(pivot_rows),
        "survives_red_team": sum(1 for row in pivot_rows if isinstance(row, dict) and row.get("pivot_verdict") == "SURVIVES_RED_TEAM"),
        "viable_with_patch": sum(1 for row in pivot_rows if isinstance(row, dict) and row.get("pivot_verdict") == "VIABLE_WITH_PATCH"),
        "needs_fresh_screen": sum(1 for row in pivot_rows if isinstance(row, dict) and row.get("pivot_verdict") == "NEEDS_FRESH_SCREEN"),
        "dropped": sum(1 for row in pivot_rows if isinstance(row, dict) and row.get("pivot_verdict") == "DROP_PIVOT"),
    }

    return {
        "workflow": "screen",
        "track": track,
        "scouts_evaluated": sorted(present_ids - {""}),
        "missing_or_failed": missing,
        "recommendation": recommendation,
        "novelty_gate_mode": "hard_gate" if novelty_is_hard else "secondary_note",
        "novelty_verdict": nov_verdict,
        "total_fatal_blockers": total_fatal,
        "live_search_status": live_status,
        "phase2_live_search_status": p2_status,
        "search_verification_required": search_req,
        "pivot_red_team_counts": pivot_counts,
        "blocking_reasons": blocking,
        "ready_to_advance": recommendation == "PROCEED_TO_PROTOTYPE" and not missing,
    }


def evaluate_gate(
    stage: str,
    reviews: list[dict],
    mode: str = "review",
    manifest: dict | None = None,
    malformed_files: list[str] | None = None,
) -> dict:
    """Deterministic fail-closed Stage 0 / 1 / 2 / 3 gate evaluator for non-Antigravity hosts."""
    items_key = "findings" if mode == "review" else "remaining_or_new_findings"
    blocking = []
    total_p0_p1 = 0

    present_ids = {
        str(r.get("reviewer_id") or r.get("pass_id") or "").strip()
        for r in reviews
        if isinstance(r, dict)
    }
    missing = _check_manifest_completeness(
        manifest, present_ids, malformed_files=malformed_files, ignore_advisory=True
    )
    if missing:
        blocking.append(f"AUDIT_INCOMPLETE:missing_or_failed_agents={missing}")

    by_id = {r.get("reviewer_id", ""): r for r in reviews if isinstance(r, dict)}
    baseline_rev = by_id.get("baseline_killer")
    theory_rev = by_id.get("theory_mechanism_critic")
    ledger_rev = by_id.get("savings_origin_auditor")
    stage1a_composite = None

    for rev in reviews:
        if not isinstance(rev, dict):
            continue
        rid = rev.get("reviewer_id", "")
        if rid in ADVISORY_REVIEWERS:
            continue
        if rid in ("clarity_main_auditor", "clarity_si_auditor"):
            if mode == "review":
                c_findings = [f for f in (rev.get("findings") or []) if isinstance(f, dict)]
                c_hp = sum(1 for f in c_findings if f.get("priority") == "highest_priority")
                c_blocking = sum(
                    1
                    for f in c_findings
                    if f.get("priority") == "highest_priority" or f.get("action_tag") in ("Fix", "Author check")
                )
                c_count = max(int(rev.get("highest_priority_count") or 0), c_hp, c_blocking)
            else:
                c_priors = [p for p in (rev.get("prior_issue_assessments") or []) if isinstance(p, dict)]
                c_open_priors = sum(
                    1 for p in c_priors if p.get("status") in ("not_addressed", "partially_addressed", "unclear")
                )
                c_regs = [f for f in (rev.get("new_regressions") or []) if isinstance(f, dict)]
                c_reg_blocking = sum(
                    1
                    for f in c_regs
                    if f.get("priority") == "highest_priority" or f.get("action_tag") in ("Fix", "Author check")
                )
                c_count = max(int(rev.get("remaining_highest_priority_count") or 0), c_reg_blocking + c_open_priors)
                if c_open_priors > 0:
                    blocking.append(f"{rid}:unresolved_prior={c_open_priors}")
            total_p0_p1 += c_count
            if rev.get("clarity_verdict") == "REVISION_REQUIRED":
                blocking.append(f"{rid}:REVISION_REQUIRED")
            continue
        p01 = (
            rev["p0_p1_count"]
            if isinstance(rev.get("p0_p1_count"), int)
            else sum(1 for it in rev.get(items_key, []) if isinstance(it, dict) and it.get("priority") == "essential")
        )
        total_p0_p1 += p01

        if rid == "code_math_auditor":
            v = rev.get("stage0_verdict", "SILENT_POLLUTION_RISK")
            ex = rev.get("execution_status", "no_runnable_targets")
            if not (p01 == 0 and v == "ALIGNED_FAIL_LOUD" and ex in ("executed_passed", "no_runnable_targets")):
                blocking.append(f"stage0_open (verdict={v}, p0_p1={p01}, exec={ex})")
        elif rid == "novelty_strategist":
            nov = (rev.get("novelty_assessment") or {}).get("novelty_verdict")
            if nov == "OVERLAP_OR_INCREMENTAL_RISK":
                blocking.append("novelty_verdict=OVERLAP_OR_INCREMENTAL_RISK")
            if rev.get("live_search_status") == "blocked_or_offline":
                blocking.append("novelty_strategist_live_search=blocked_or_offline")
        elif rid == "reproducibility_code":
            if rev.get("reproducibility_rating") == "insufficient":
                blocking.append("reproducibility_rating=insufficient")

        if mode == "recheck" and rev.get("domain_verdict") in (
            "not_ready_important_info_missing",
            "not_ready_major_gaps_remain",
        ):
            blocking.append(f"{rid}:{rev['domain_verdict']}")

    if any(x is not None for x in (baseline_rev, theory_rev, ledger_rev)):
        baseline_v = baseline_rev.get("baseline_verdict", "REPAIR_RISK_PILOT_REQUIRED") if baseline_rev else None
        baseline_p01 = (
            baseline_rev["p0_p1_count"] if (baseline_rev and isinstance(baseline_rev.get("p0_p1_count"), int))
            else (sum(1 for it in baseline_rev.get(items_key, []) if isinstance(it, dict) and it.get("priority") == "essential") if baseline_rev else 0)
        )
        baseline_p0 = (
            baseline_rev["p0_count"] if (baseline_rev and isinstance(baseline_rev.get("p0_count"), int))
            else (0 if baseline_v in ("SOLID_BASELINE", "MECHANISM_SOLID_PARITY_FIX_NEEDED") else baseline_p01)
        ) if baseline_rev else 0
        if baseline_v == "MECHANISM_SOLID_PARITY_FIX_NEEDED" and baseline_p0 > 0:
            baseline_v = "HANDICAPPED_BASELINE_RERUN_REQUIRED"

        theory_p01 = (
            theory_rev["p0_p1_count"] if (theory_rev and isinstance(theory_rev.get("p0_p1_count"), int))
            else (sum(1 for it in theory_rev.get(items_key, []) if isinstance(it, dict) and it.get("priority") == "essential") if theory_rev else 0)
        )
        theory_v = (theory_rev.get("theory_verdict") or ("SOUND_WITHIN_SCOPE" if theory_p01 == 0 else "LOCAL_THEORY_GAPS")) if theory_rev else None
        theory_p0 = (
            theory_rev["p0_count"] if (theory_rev and isinstance(theory_rev.get("p0_count"), int))
            else (1 if theory_v == "FUNDAMENTALLY_INVALID" else 0)
        ) if theory_rev else 0
        if theory_v and theory_v != "FUNDAMENTALLY_INVALID" and theory_p0 > 0:
            theory_v = "FUNDAMENTALLY_INVALID"

        ledger_rows = (ledger_rev.get("savings_origin_ledger") or []) if ledger_rev else []
        ledger_v = ledger_rev.get("overall_ledger_verdict", "SCOPED_MIXED_ORIGIN") if ledger_rev else None
        ledger_p01 = (
            ledger_rev["p0_p1_count"] if (ledger_rev and isinstance(ledger_rev.get("p0_p1_count"), int))
            else (sum(1 for it in ledger_rev.get(items_key, []) if isinstance(it, dict) and it.get("priority") == "essential") if ledger_rev else 0)
        )
        ledger_p0 = (
            ledger_rev["p0_count"] if (ledger_rev and isinstance(ledger_rev.get("p0_count"), int))
            else (1 if ledger_v == "COLLAPSED_OR_NET_NEGATIVE" else 0)
        ) if ledger_rev else 0
        undisclosed_severe = sum(
            1
            for row in ledger_rows
            if isinstance(row, dict)
            and row.get("disclosed_and_scoped") is False
            and (
                row.get("residual_survival") == "COLLAPSES_OR_NET_NEGATIVE"
                or (row.get("origin_buckets") or {}).get("bucket2_compromise_class") == "B2_unpriced_or_goalpost_shift"
                or (row.get("origin_buckets") or {}).get("bucket3_ledger_class") == "C2_exceeds_or_inverts_gain"
            )
        )
        if undisclosed_severe > 0 and ledger_p0 == 0:
            ledger_p0 = undisclosed_severe
            ledger_p01 = max(ledger_p01, ledger_p0)
        if ledger_rows and all(isinstance(row, dict) and row.get("residual_survival") == "COLLAPSES_OR_NET_NEGATIVE" for row in ledger_rows):
            ledger_v = "COLLAPSED_OR_NET_NEGATIVE"
            ledger_p0 = max(ledger_p0, 1)
            ledger_p01 = max(ledger_p01, ledger_p0)
        elif ledger_p0 > 0 and ledger_rows and not any(isinstance(row, dict) and row.get("residual_survival") == "SURVIVES_IN_SCOPED_REGIME" for row in ledger_rows):
            ledger_v = "COLLAPSED_OR_NET_NEGATIVE"

        ledger_survives = (
            ledger_rev is not None
            and ledger_v in ("CLEAN_CONSERVED", "SCOPED_MIXED_ORIGIN")
            and (
                any(isinstance(row, dict) and row.get("residual_survival") == "SURVIVES_IN_SCOPED_REGIME" for row in ledger_rows)
                or (ledger_v == "CLEAN_CONSERVED" and not ledger_rows)
            )
        )
        comp_p0 = baseline_p0 + theory_p0 + ledger_p0
        comp_p01 = baseline_p01 + theory_p01 + ledger_p01
        if (
            missing
            or (ledger_rev is not None and (ledger_v == "COLLAPSED_OR_NET_NEGATIVE" or ledger_p0 > 0))
            or (theory_rev is not None and (theory_v == "FUNDAMENTALLY_INVALID" or theory_p0 > 0))
            or (baseline_rev is not None and ((baseline_p0 > 0 and not ledger_survives) or (ledger_rev is None and theory_rev is None and baseline_v in ("HANDICAPPED_BASELINE_RERUN_REQUIRED", "REPAIR_RISK_PILOT_REQUIRED"))))
        ):
            comp_v = "HARD_BLOCK_COLLAPSED"
        elif (
            comp_p0 == 0
            and comp_p01 == 0
            and (ledger_rev is None or ledger_v == "CLEAN_CONSERVED")
            and (baseline_rev is None or baseline_v == "SOLID_BASELINE")
            and (theory_rev is None or theory_v == "SOUND_WITHIN_SCOPE")
        ):
            comp_v = "CLEAN_PASS"
        else:
            comp_v = "PASS_WITH_SCOPE_TRIM"

        stage1a_composite = {
            "composite_verdict": comp_v,
            "savings_origin_verdict": ledger_v,
            "baseline_verdict": baseline_v,
            "theory_verdict": theory_v,
            "baseline_p0_count": baseline_p0,
            "theory_p0_count": theory_p0,
            "savings_origin_p0_count": ledger_p0,
            "p0_count": comp_p0,
            "p0_p1_count": comp_p01,
            "can_advance_to_stage1b": (not missing) and (comp_v in ("CLEAN_PASS", "PASS_WITH_SCOPE_TRIM")),
        }
        if comp_v != "CLEAN_PASS":
            blocking.append(f"stage1a_open (composite_verdict={comp_v}, savings_origin={ledger_v}, baseline={baseline_v}, theory={theory_v}, p0_p1={comp_p01})")

    if total_p0_p1 > 0:
        blocking.insert(0, f"total_p0_p1_count={total_p0_p1}")

    return {
        "stage": stage,
        "mode": mode,
        "reviewers_evaluated": [r.get("reviewer_id", "unknown") for r in reviews if isinstance(r, dict)],
        "missing_or_failed_agents": missing,
        "total_p0_p1_count": total_p0_p1,
        "stage1a_composite_gate": stage1a_composite,
        "blocking_reasons": blocking,
        "ready_to_advance": len(blocking) == 0,
    }


def _load_results_dir(res_dir: Path) -> tuple[list[dict], list[str]]:
    loaded = []
    malformed = []
    for p in sorted(res_dir.glob("*.json")):
        if p.name in ("manifest.json", "gate_result.json", "run_summary.json"):
            continue
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            malformed.append(p.name)
            continue
        if isinstance(obj, list):
            for item in obj:
                if isinstance(item, dict):
                    loaded.append(item)
        elif isinstance(obj, dict):
            loaded.append(obj)
        else:
            malformed.append(p.name)
    return loaded, malformed


def _parse_reviewers_arg(items: list[str]) -> list[str]:
    out = []
    for item in items:
        for part in item.split(","):
            part = part.strip()
            if part:
                out.append(part)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Cross-host prompt exporter & fail-closed gate evaluator")
    sub = parser.add_subparsers(dest="command", required=True)

    p_exp = sub.add_parser("export", help="Export exact per-agent prompts and JSON schemas")
    p_exp.add_argument("--workflow", choices=("review", "screen", "loop", "clarity"), required=True)
    p_exp.add_argument("--out-dir", required=True, help="Output directory for prompts, schemas, and manifest.json")
    p_exp.add_argument("--stage", default="stage0", help="Stage for --workflow review (stage0, stage1a, stage1b, stage1, stage2, stage2a, stage2b, stage3)")
    p_exp.add_argument("--mode", default="review", choices=("review", "recheck"))
    p_exp.add_argument("--report", nargs="*", default=[], help="Manuscript / spec file path(s)")
    p_exp.add_argument("--extra-files", nargs="*", default=[], help="Code, configs, tests, .bib, or SI file(s)")
    p_exp.add_argument("--reader-report", nargs="*", default=[], help="Compiled PDF path(s) for average_reader / clarity_*")
    p_exp.add_argument("--main-files", nargs="*", default=[], help="Explicit Main file(s) for --workflow clarity")
    p_exp.add_argument("--si-files", nargs="*", default=[], help="Explicit SI file(s) for --workflow clarity")
    p_exp.add_argument("--bib-files", nargs="*", default=[], help="Bibliography .bib file(s) for --workflow clarity")
    p_exp.add_argument("--figure-files", nargs="*", default=[], help="Figure/diagram file(s) for --workflow clarity")
    p_exp.add_argument("--reviewers", nargs="*", default=[], help="Explicit reviewer/pass subset (space or comma separated)")
    p_exp.add_argument("--stage1a-ledger", default="", help="Stage 1A results dir, savings_origin JSON, or ledger text/file for stage1b anchoring")
    p_exp.add_argument("--prior-art-summary", default="", help="Path or text of pre-compiled prior-art brief (for offline Stage 1B / screen)")
    p_exp.add_argument("--candidate-pivots", default="", help="JSON file containing candidate_pivots / pivot_options for Phase 2 Pivot Red-Team")
    p_exp.add_argument("--include-pivot-red-team", action="store_true", help="Export Phase 2 Pivot Red-Team prompt when candidate pivots are provided")
    p_exp.add_argument("--track", default="auto", help="Track for --workflow screen/loop (numerical_algorithm, pure_theory, engineering_portfolio, auto)")
    p_exp.add_argument("--idea", default="", help="Idea pitch text for --workflow screen")
    p_exp.add_argument("--idea-files", nargs="*", default=[], help="Idea note file(s) for --workflow screen")
    p_exp.add_argument("--problem-space", default="", help="Target problem space for --workflow loop")
    p_exp.add_argument("--graveyard-json", default="", help="Optional JSON file with {graveyard: [...], design_space_constraints: [...]} for --workflow loop")
    p_exp.add_argument("--cutoff-year", type=int, default=None, help="Optional temporal cutoff year for screen/review/loop")
    p_exp.add_argument("--domain", default="", help="Explicit research domain (auto-suppresses mismatched local overlay)")
    p_exp.add_argument("--target-venue", default="", help="Target venue or agency")
    p_exp.add_argument("--args-json", default="", help="Optional JSON file with full workflow Args overrides")

    p_gate = sub.add_parser("gate", help="Evaluate fail-closed gate over collected JSON output files")
    p_gate.add_argument("--workflow", default="review", choices=("review", "clarity", "screen"))
    p_gate.add_argument("--stage", default="stage1a", help="Stage label for --workflow review")
    p_gate.add_argument("--mode", default="review", choices=("review", "recheck"))
    p_gate.add_argument("--track", default="numerical_algorithm", help="Track for --workflow screen")
    p_gate.add_argument("--manifest", default="", help="Optional manifest.json from export (enforces fail-closed completeness)")
    p_gate.add_argument("--results-dir", required=True, help="Directory of reviewer/scout/pass output *.json files")

    p_led = sub.add_parser("extract-ledger", help="Extract compact Stage 1A Savings-Origin anchor brief for Stage 1B")
    p_led.add_argument("--results-dir", required=True, help="Stage 1A results directory or savings_origin_auditor JSON file")
    p_led.add_argument("--out", default="", help="Optional output file path (prints to stdout if omitted)")

    args = parser.parse_args()

    if args.command == "extract-ledger":
        text = extract_stage1a_ledger(args.results_dir)
        if not text:
            print("ERROR: No savings_origin_auditor ledger found.", file=sys.stderr)
            return 1
        if args.out:
            out_p = Path(args.out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(text + "\n", encoding="utf-8")
        else:
            print(text)
        return 0

    if args.command == "export":
        payload = {}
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
                payload["reviewers"] = _parse_reviewers_arg(args.reviewers)
            if args.stage1a_ledger:
                ledger_txt = extract_stage1a_ledger(args.stage1a_ledger)
                if ledger_txt:
                    payload["stage1a_ledger"] = ledger_txt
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
                payload["passes"] = _parse_reviewers_arg(args.reviewers)
        elif args.workflow == "loop":
            payload.setdefault("track", "numerical_algorithm" if args.track == "auto" else args.track)
            if args.problem_space:
                payload["problem_space"] = args.problem_space
            if args.graveyard_json:
                gdata = json.loads(Path(args.graveyard_json).read_text(encoding="utf-8"))
                payload["initial_graveyard"] = gdata.get("graveyard", [])
                payload["initial_constraints"] = gdata.get("design_space_constraints", [])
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
            payload["candidate_pivots"] = _load_candidate_pivots(args.candidate_pivots)
            payload["skip_pivot_red_team"] = False
        elif args.include_pivot_red_team:
            payload["skip_pivot_red_team"] = False
        if args.cutoff_year is not None:
            payload["cutoff_year"] = args.cutoff_year
        if args.domain:
            payload["domain"] = args.domain
        if args.target_venue:
            payload["target_venue"] = args.target_venue

        manifest = export_prompts(args.workflow, payload, Path(args.out_dir))
        print(json.dumps(manifest, indent=2))
        return 0

    res_dir = Path(args.results_dir)
    loaded, malformed = _load_results_dir(res_dir)
    manifest_obj = None
    if args.manifest:
        mp = Path(args.manifest)
        if not mp.is_file():
            print(f"ERROR: manifest not found: {mp}", file=sys.stderr)
            return 2
        manifest_obj = json.loads(mp.read_text(encoding="utf-8"))

    if args.workflow == "clarity":
        gate = evaluate_clarity_gate(loaded, mode=args.mode, manifest=manifest_obj, malformed_files=malformed)
    elif args.workflow == "screen":
        eff_track = args.track
        if manifest_obj and isinstance(manifest_obj.get("args"), dict) and manifest_obj["args"].get("track") not in (None, "", "auto"):
            eff_track = str(manifest_obj["args"]["track"])
        gate = evaluate_screen_gate(loaded, track=eff_track, manifest=manifest_obj, malformed_files=malformed)
    else:
        gate = evaluate_gate(args.stage, loaded, mode=args.mode, manifest=manifest_obj, malformed_files=malformed)

    print(json.dumps(gate, indent=2))
    return 0 if gate["ready_to_advance"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
