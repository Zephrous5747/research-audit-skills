# Workflow `Args` Reference & Invocation Recipes

Invoke `run_workflow` with `ScriptPath` resolved to `<skill_dir>/scripts/review_panel.py` (relative to `scientific-report-review/SKILL.md`). Optional gitignored `local_config.yaml` and `local_overlay.md` at workspace `.agents/skills/` or the skill suite root are loaded automatically if present.

## Stage Routing & Sandbox Capabilities

| `stage` | Default Reviewer(s) | Default `agent_type` | Gate / Purpose |
| :--- | :--- | :--- | :--- |
| `stage0` *(default)* | `code_math_auditor` | `self` (no repo edits; ≤5 fast `<15 s` read-only `--smoke`/`pytest`/micro-probe commands) | Hard gate before `sbatch` & Stage 1 (`ALIGNED_FAIL_LOUD`, `p0_p1_count == 0`) |
| `stage1a` | Offline parallel blind trio: `baseline_killer`, `theory_mechanism_critic`, `savings_origin_auditor` | `research` | Composite Stage 1A Gate (`CLEAN_PASS` / `PASS_WITH_SCOPE_TRIM` / `HARD_BLOCK_COLLAPSED`), bounded 1–3 rounds |
| `stage1b` | `supervisor_strategist` + auto 1-round Pivot Red-Team | `self` (no edits/shell; 2–4 live `search_web` prior-art queries) | Live novelty/venue-bar & Referee #2 strategy anchored to `savings_origin_auditor` verified `residual_survival` (`stage1a_ledger`) |
| `stage1` | Phase 1 blind trio (`baseline_killer`, `theory_mechanism_critic`, `savings_origin_auditor`) $\to$ Phase 2 anchored `supervisor_strategist` + Pivot Red-Team | Stage 1A trio: `research`; `supervisor_strategist`: `self` | Combined two-phase Stage 1 with automatic `savings_origin_auditor` $\to$ `supervisor_strategist` `residual_survival` ledger handoff |
| `stage2` *(default Stage 2)* | Lean 3-pillar audit: `structure_narrative` + `average_reader` (2-pass `flash`) + `reproducibility_code` + `claims_definitions` + `conciseness_editor` | `research` | Optional computational-paper audit: skimmability, provenance/spec-sync & compression (`prose_style` / `figures_refs_format` decoupled as opt-in) |
| `stage2a` | `structure_narrative`, `reproducibility_code`, `claims_definitions`, `average_reader` *(review only, `flash`)*; opt-in `student_reviewer` (strict offline sequential zero-lookahead sophomore derivation, definition & forward-reference audit, advisory) and `clarity_main_auditor` + `clarity_si_auditor` (dual-pass supervisor clarity & compiled-PDF layout audit loading `manuscript-clarity-audit`, blocking on `Fix`/`Author check`/`highest_priority`) via `reviewers` | `research` | Skimmability, provenance, Main↔SI spec sync, blind average-reader & optional blind sequential student / supervisor clarity audits |
| `stage2b` | `conciseness_editor` | `research` | Anti-ping-pong Main + SI squeeze alone (e.g., final squeeze right before Stage 3) |
| `stage3` | `grammar_humanizer`; opt-in `prose_style` / `figures_refs_format` via `reviewers` | `research` | Optional decoupled prose/formatting polish (hard-gated after Stages 0, 1 & 2) |

---

## Optional `Args` Knobs

- `mode`: `"review"` (default) or `"recheck"` (auto-enabled when `previous_review`, `diff_file`, `git_ref`, or `original_report` is passed).
- `diff_file` / `git_ref`: Preferred for `recheck` mode — scopes reviewers to prior open P0/P1 issues + the unified diff (`git diff <git_ref>`), cutting recheck tokens 50–70% and preventing goalpost-shifting.
- `iteration`: `1`–`3` for bounded `stage1a` (hard-capped at `3`).
- `extra_files`: Code, configs, tests, `.bib`, `.log`/`.blg`, plotting scripts, SI, or archive manifests.
- `doc_type`: `"paper"` (default), `"report"`, `"proposal"`, `"nsf"`, or `"nih"` (enables Layer 6 proposal mode in `grammar_humanizer`).
- `target_venue`: Target journal/conference/agency (e.g., `"Nature Computational Science"`, `"NeurIPS"`, `"Phys. Rev. X"`, `"NSF"`).
- `prior_art_summary`: Optional pre-compiled prior-art brief (supplied to `theory_mechanism_critic`, `supervisor_strategist`, and Stage 1 Pivot Red-Team; supports offline `agent_type="research"` runs via `used_supplied_brief`).
- `stage1a_ledger`: Optional path, text, or JSON of Stage 1A `savings_origin_auditor` verified `residual_survival` ledger for standalone `stage1b` runs (automatically extracted and passed to `supervisor_strategist` inside combined `stage1`).
- `cutoff_year`: Optional integer upper-bound year (e.g., `2025`) for retrospective pre-cutoff evaluations; bounds `search_window` and injects an explicit `<= <cutoff_year>-12-31` prior-art directive.
- `length_budget`: Optional target page/figure/table budget for `stage2` / `stage2b` (`conciseness_editor`).
- `protected_requirements`: Optional path/text of Stage 1/2A facts/provenance items `conciseness_editor` must preserve via compress/demote/archive and never cut.
- `voice_sample`: Optional path(s) to author's prior paper(s) for Stage 3 voice matching (`grammar_humanizer`).
- `reviewers`: Explicit subset override from `["code_math_auditor", "baseline_killer", "theory_mechanism_critic", "savings_origin_auditor", "supervisor_strategist", "structure_narrative", "reproducibility_code", "claims_definitions", "conciseness_editor", "average_reader", "student_reviewer", "clarity_main_auditor", "clarity_si_auditor", "prose_style", "figures_refs_format", "grammar_humanizer"]`.
- `agent_type`: `"auto"` (default per-reviewer routing above), or explicit `"research"` / `"self"` override *(note: `student_reviewer` is hard-pinned to offline `"research"` with zero internet/search even if `agent_type="self"`)*.
- `candidate_pivots`: Optional list of candidate Pivots to audit via the bounded 1-round Stage 1/1B Pivot Red-Team mini-pass (if omitted, automatically audits `supervisor_strategist`'s `candidate_pivots`).
- `skip_pivot_red_team`: Set `true` to skip the bounded 1-round Pivot Red-Team mini-pass in Stage 1/1B.
- `skip_lint`: Set `true` to skip the 0-token deterministic pre-linter (`scripts/preflight_lint.py`).
- `skip_local_overlay`: `"auto"` (default: auto-suppresses lab `local_overlay.md` and domain-specific venues/arXiv categories when an explicit `domain` has zero overlap with `local_config.yaml`'s `default_domain`), `true` (always skip), or `false` (force apply if present).
- `model`: `"inherit"` (default), `"pro"`, `"flash"`, or `"flash_lite"`.
- `reader_model`: Model tier for `average_reader` (default `"flash"` — fast impatient-skimmer reader reading compiled Main + SI PDFs only).
- `reader_report`: Optional compiled PDF path(s) for `average_reader` and opt-in `clarity_main_auditor` / `clarity_si_auditor` (e.g., `["reports/manuscript.pdf", "reports/supplement.pdf"]`) so they inspect rendered figures/tables/page-breaks while `.tex` source files supply exact quotes; falls back to `report`.
- `reader_two_pass`: `"auto"` (default: automatically runs Pass 1 Main-only with SI withheld $\to$ Pass 2 Main+SI follow-up whenever `average_reader` receives $\ge 2$ files in `review` mode), `true`, or `false` (force single-pass).
- `student_model`: Model tier for opt-in Stage 2A `student_reviewer` (defaults to `model` / `"inherit"`, **not** `"flash"`, so algebraic derivation checking stays strong).
- `clarity_model`: Model tier for opt-in Stage 2 supervisor clarity auditors (`clarity_main_auditor`, `clarity_si_auditor`; defaults to `model` / `"inherit"`). They receive Main/SI `.tex` + `reader_report` compiled PDFs + `.bib`/figures in `extra_files` while **withholding `preflight_lint`** (preserving the Negative Scope Fence).
- `student_sequential`: `"auto"` (default: physically feeds `student_reviewer` the Main manuscript one section/chunk at a time in strict linear order with later sections and SI withheld until their turn, enforcing zero-lookahead order-of-introduction and `forward_reference_violations` auditing whenever $\ge 2$ sequential chunks/stages exist in `review` mode), `true`, or `false` (force single-pass).
- `student_background`: Allowed math/physics background preset for `student_reviewer`: `"stem_sophomore"` *(Public Core default — first 2 years of undergrad math/stats/classical physics, zero QM)* or `"stem_plus_intro_qm"` *(adds elementary 1st-course QM postulates/bra-ket notation only; still bans second quantization, quantum circuits, many-body/quantum chemistry conventions, and unstated units/norms/subspaces)*. Optional `default_student_background` in gitignored `local_config.yaml` is auto-suppressed back to `"stem_sophomore"` on cross-domain runs.

---

## JSON Payload Recipes

### Stage 0 — Pre-HPC / Code-to-Math Gate (`code_math_auditor` with live `--smoke`/`pytest`)
```json
{
  "stage": "stage0",
  "report": ["reports/manuscript.tex"],
  "extra_files": [
    "src/",
    "tests/",
    "cluster/"
  ],
  "domain": "computational science / physics"
}
```

### Stage 1A — Offline Parallel Blind Science-Validity Trio (Round 1 → Diff-Scoped Recheck)
```json
{
  "stage": "stage1a",
  "iteration": 1,
  "report": ["reports/manuscript.tex"],
  "extra_files": ["src/baselines.py", "src/method.py"]
}
```
```json
{
  "stage": "stage1a",
  "mode": "recheck",
  "iteration": 2,
  "previous_review": "reports/review_stage1a_round1.md",
  "git_ref": "HEAD~1",
  "report": ["reports/manuscript.tex"],
  "extra_files": ["src/baselines.py", "src/method.py"]
}
```

### Stage 1B — Live Web/arXiv Novelty, Strategy & Pivot Red-Team (`supervisor_strategist`)
```json
{
  "stage": "stage1b",
  "report": ["reports/manuscript.tex", "reports/supplement.tex"],
  "stage1a_ledger": "reports/stage1a_ledger.json",
  "target_venue": "top domain journal",
  "domain": "computational science / physics"
}
```

### Stage 2 (Combined 2A + 2B Default) & Standalone Stage 2B Squeeze
```json
{
  "stage": "stage2",
  "report": ["reports/manuscript.tex", "reports/supplement.tex"],
  "extra_files": ["reports/refs.bib", "README.md"],
  "length_budget": "Main <= 10 pages, <= 5 figs, <= 3 tables; SI <= 15 pages"
}
```
```json
{
  "stage": "stage2b",
  "report": ["reports/manuscript.tex", "reports/supplement.tex"],
  "protected_requirements": "reports/review_stage2a.md",
  "length_budget": "Main <= 10 pages, <= 5 figs, <= 3 tables; SI <= 15 pages"
}
```

### Stage 2A Opt-In Blind Sophomore Derivation Audit (`student_reviewer`, Strict Offline)
```json
{
  "stage": "stage2a",
  "reviewers": [
    "structure_narrative",
    "reproducibility_code",
    "claims_definitions",
    "average_reader",
    "student_reviewer"
  ],
  "student_background": "stem_plus_intro_qm",
  "report": ["reports/manuscript.tex", "reports/supplement.tex"],
  "reader_report": ["reports/manuscript.pdf", "reports/supplement.pdf"]
}
```

### Stage 2 Opt-In Supervisor Clarity & SI Layout Audit (`clarity_main_auditor` + `clarity_si_auditor`, Side-by-Side with `student_reviewer`)
```json
{
  "stage": "stage2a",
  "reviewers": [
    "clarity_main_auditor",
    "clarity_si_auditor",
    "student_reviewer"
  ],
  "report": ["reports/manuscript.tex", "reports/supplement.tex"],
  "reader_report": ["reports/manuscript.pdf", "reports/supplement.pdf"],
  "extra_files": ["reports/refs.bib"]
}
```

### Stage 3 — Natural Prose & Word Editing Pass (After Stages 0, 1, 2 Pass)
```json
{
  "stage": "stage3",
  "report": ["reports/manuscript.tex"],
  "doc_type": "paper",
  "target_venue": "top domain journal",
  "voice_sample": ["reports/prior_paper.pdf"]
}
```

### Standalone 0-Token Pre-Linter CLI
```bash
python <skill_dir>/scripts/preflight_lint.py reports/manuscript.tex reports/refs.bib
```
