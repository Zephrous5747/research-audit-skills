# Research Audit Skills

**Pre-compute & scientific-validity auditing for quantitative and computational research** — catch broken code-to-math assumptions, handicapped baselines, and scooped ideas *before* burning HPC hours or drafting a paper.

Core pipeline: **Idea Screen → Code-to-Math Gate (Stage 0: `code_math_auditor`) → Blind Science-Validity Trio (Stage 1A: `baseline_killer` + `theory_mechanism_critic` + `savings_origin_auditor`) → Live Novelty & Pivot Red-Team (Stage 1B: `novelty_strategist` anchored to `savings_origin_auditor` residual survival)**, plus a lean optional manuscript audit (Stage 2–3) as a companion side-product.

## Why This Exists

Most AI research tools focus on polishing prose. In computational science, the expensive mistakes happen much earlier: silent `except` fallbacks, evaluator leakage, self-sabotaged baselines, or spending three months on an algorithm beaten by a 20-line standard baseline. These skills audit **validity first** using isolated blind reviewers (zero cross-talk) and fail-closed gates.

### Design Principle: One-Way, Report-Once Isolation (No Agent-to-Agent Chat)

Every reviewer runs as an **isolated, one-shot, schema-bound report** — never a multi-turn conversation between reviewers or with the main agent:
- **Zero agent-to-agent chat** prevents compounding hallucinations, sycophantic drift, and wasted time cleaning up circular debates.
- **One-way return only** — each reviewer inspects the artifacts independently, emits a single structured JSON report, and terminates; the main agent verifies and synthesizes once.
- **Recommendation when customizing or running on Claude Code / Codex:** keep this boundary intact — dispatch every exported reviewer prompt as a single-turn, report-once subagent rather than a conversational loop.

## The 7 Skills

### Core Pre-Compute & Validity Gates *(Primary Focus)*
| Skill | When to use it | What it catches |
| :--- | :--- | :--- |
| **`idea-novelty-screen`** | Before writing code | Live arXiv/web overlap, theoretical/scaling traps, cheap baseline floors, and a 1-round blind Pivot Red-Team (outputs a 1-page Go/Pivot/Kill card). |
| **`idea-falsification-loop`** | Exploring a new problem space | Bounded autonomous Generator + Falsification loop (`max_rounds <= 5`) chaining `idea-novelty-screen` and optional `<60 s` CPU Day-1 pilots gated by Stage 0 & Stage 1A, maintaining a `GRAVEYARD` to block repackaging killed ideas. |
| **`code-math-alignment`** *(Stage 0)* | Right after coding, before cluster sweeps | Code-vs.-equation mismatches, silent fallbacks/clips, missing thread locks/atomic writes, evaluator oracle/null-model exploits, and `<10 s` local `--smoke` checks. |
| **`baseline-killer-audit`** *(Stage 1A)* | After initial pilot results | Tries to break your headline claim with a simple baseline (minimal patch, library call, or ≤ ~50-line textbook baseline), checks Repair vs. Discovery, feature/interaction asymmetries, and external literature faithfulness. |
| **`savings-origin-audit`** *(Stage 1A)* | Alongside baselines & theory | Forensic 3-bucket savings-origin & budget-conservation ledger (Mechanism A / Compromise B1–B2 / Second Ledger C1–C2), oracle/cap-artifact/offline-cost scans, anti-"Honesty Penalty" calibration, and net residual-survival grading. |

### Full Panel & Optional Manuscript Companion
| Skill | When to use it | What it covers |
| :--- | :--- | :--- |
| **`scientific-report-review`** | Full code + draft audit | Orchestrates **Stage 0** + **Stage 1A/1B** (with Pivot Red-Team), plus an **optional slim Stage 2 manuscript audit** across 3 high-signal checks: **(1) Skimmability** (`structure_narrative` + 2-pass Main-blind-to-SI `average_reader` skimmer + 0-token math-wall linter), **(2) Provenance, Main↔SI Spec Sync & Citations** (`reproducibility_code` + `claims_definitions` + opt-in `student_reviewer` + opt-in `clarity_main_auditor`/`clarity_si_auditor` + arXiv/Crossref verifier), and **(3) Compression & Triage** (`conciseness_editor`). Micro-style/prose polish (`prose_style`, `figures_refs_format`, `grammar_humanizer`) is decoupled as opt-in Stage 3. |
| **`manuscript-clarity-audit`** *(Standalone / Stage 2 Opt-In)* | Pre-submission Main + SI clarity audit | Dual-pass supervisor-grade clarity audit (`clarity_main_auditor` + `clarity_si_auditor`) with a Negative Scope Fence (ignores typos/grammar/formatting while preserving factual checks of cited methods), Main+SI split with `.tex`/`.pdf` modality separation, `Fix`/`Clarity`/`Author check` no-invention taxonomy, and fail-closed Blocking vs. Advisory gate. |

**See real output structure:** [examples/01_idea_screen_kill_card.md](examples/01_idea_screen_kill_card.md) · [examples/02_precompute_stage0_stage1_audit.md](examples/02_precompute_stage0_stage1_audit.md)

## Platform Compatibility (Honest Boundary)

| Component | Antigravity | Claude Code / OpenAI Codex | DeepSeek / Kimi / OpenAI-Compatible APIs |
| :--- | :--- | :--- | :--- |
| **`code-math-alignment`, `baseline-killer-audit`, `savings-origin-audit` & `manuscript-clarity-audit` (`SKILL.md`)** | Native | Native | Exported prompts + schemas via `scripts/export_panel.py` |
| **CLI tools (`preflight_lint.py`, `verify_citations.py`)** | Native (Python stdlib) | Native (Python stdlib) | Native (Python stdlib) |
| **Parallel multi-agent workflows (`screen_idea.py`, `review_panel.py`, `run_idea_loop.py`, `clarity_audit.py`)** | Native via `run_workflow` | Export exact prompts/schemas (`scripts/export_panel.py`), dispatch with host subagents, run `--manifest` fail-closed gate | Native zero-dependency parallel runner (`scripts/run_openai_compat.py`) with `<think>` stripping, schema retries, offline fail-closed guards, optional Kimi `$web_search`, and automatic gate evaluation |
| **Local `--smoke` shell execution (Stage 0) & live web search (Stage 1B / `screen`)** | Native | Native via host tools | Headless API runs fail closed on unexecuted code (`blocked_by_permission`) and unverified web search (`blocked_or_offline`) unless you supply a pre-searched `--prior-art-summary` or enable Kimi `--enable-kimi-web-search` |

## Quick Install

```bash
git clone https://github.com/Zephrous5747/research-audit-skills.git
cd research-audit-skills

python scripts/manage_skills.py install --target antigravity   # ~/.gemini/config/skills
# or: --target claude  (~/.claude/skills)
# or: --target codex   (~/.codex/skills)
```

Update anytime with `git pull` + re-running `install` (existing `local_config.yaml` and `local_overlay.md` are preserved).

## Quick Usage

**In agent chat (natural language):**
- *"Screen this idea before I code it: ..."* (`idea-novelty-screen`)
- *"Run a 3-round idea falsification loop in numerical linear algebra for sparse preconditioners (paper-only)."* (`idea-falsification-loop`)
- *"Run Stage 0 code-to-math audit on `src/` against `methods.tex` before I submit `sbatch`."* (`code-math-alignment`)
- *"Try to kill our benchmark speedup with a simple baseline."* (`baseline-killer-audit`)
- *"Audit where our claimed 10× speedup actually comes from—structure, compromise, or hidden costs."* (`savings-origin-audit`)
- *"Run Stage 1B + Stage 2 on `manuscript.tex` and `supplement.tex`."* (`scientific-report-review`)
- *"Run a dual-pass Main + SI clarity audit on `manuscript.tex` and `supplement.tex` (with compiled PDFs) before submission."* (`manuscript-clarity-audit`)

**Standalone zero-dependency CLI tools (any host or CI):**
```bash
# 0-token code hygiene, LaTeX, and math-wall/storyflow linter
python scientific-report-review/scripts/preflight_lint.py src/ manuscript.tex refs.bib

# Lightweight arXiv / Crossref / Semantic Scholar citation verifier (use --offline for syntax only)
python scientific-report-review/scripts/verify_citations.py refs.bib manuscript.tex --format md

# Export exact Stage 1A / 1B / Clarity / Screen prompts & schemas for Claude Code / Codex subagents
python scripts/export_panel.py export --workflow review --stage stage1a --report manuscript.tex --extra-files src/ --out-dir .audit_stage1a
python scripts/export_panel.py gate --workflow review --stage stage1a --manifest .audit_stage1a/manifest.json --results-dir .audit_stage1a/results

# Chain Stage 1A savings-origin ledger directly into Stage 1B
python scripts/export_panel.py export --workflow review --stage stage1b --report manuscript.tex --stage1a-ledger .audit_stage1a/results --out-dir .audit_stage1b

# Standalone Main + SI clarity audit export & fail-closed gate
python scripts/export_panel.py export --workflow clarity --main-files manuscript.tex --si-files supplement.tex --bib-files refs.bib --out-dir .audit_clarity
python scripts/export_panel.py gate --workflow clarity --manifest .audit_clarity/manifest.json --results-dir .audit_clarity/results

# Zero-dependency parallel runner for DeepSeek, Kimi (Moonshot AI / CN), OpenAI, OpenRouter & custom endpoints
# Set DEEPSEEK_API_KEY or MOONSHOT_API_KEY (add --dry-run to preview requests with 0 tokens)
python scripts/run_openai_compat.py run --provider deepseek --workflow review --stage stage1a --report manuscript.tex --extra-files src/ --out-dir .audit_deepseek
python scripts/run_openai_compat.py run --provider kimi --enable-kimi-web-search --workflow review --stage stage1b --report manuscript.tex --stage1a-ledger .audit_deepseek/results --out-dir .audit_kimi_1b
python scripts/run_openai_compat.py run --provider kimi --workflow clarity --main-files manuscript.tex --si-files supplement.tex --bib-files refs.bib --out-dir .audit_kimi_clarity
```

## Optional: Lab Customization & Testing

- Copy `config.example.yaml` → `local_config.yaml` (and optionally `local_overlay.example.md` → `local_overlay.md`) inside your installed skills folder to set your group's default domain, venues, or cluster rules. Both are `.gitignore`d and auto-suppressed whenever you audit a paper in a different domain.
- Verify locally: `pytest -q tests/test_skills_suite.py` (`< 1 s`, zero LLM calls).

## License

[MIT](LICENSE)
