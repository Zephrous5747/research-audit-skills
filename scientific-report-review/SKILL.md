---
name: scientific-report-review
description: >-
  Pre-compute & scientific-validity blind multi-agent audit suite for
  quantitative/computational research, plus an optional lean manuscript audit
  and prose pass. Enforces code-first and science-first gating: Stage 0
  (`code_math_auditor` + read-only `--smoke`/`pytest`), Stage 1A (offline
  parallel blind trio: `baseline_killer` + `theory_mechanism_critic` +
  `savings_origin_auditor` with composite gate), Stage 1B (live web/arXiv
  novelty `supervisor_strategist` anchored to `savings_origin_auditor` residual
  survival + 1-round Pivot Red-Team), Stage 2 (optional lean 3-pillar manuscript
  audit), and Stage 3 (optional decoupled prose polish). Use for pre-HPC
  code-to-math gates, baseline/theory/budget-conservation/novelty reviews,
  compression, or pre-submission checks.
---

# Scientific Report Review (Four-Stage Code-First & Science-First Blind Panel)

Enforces a **4-stage sequential pipeline** (`Stage 0 → Stage 1A/1B → Stage 2 → Stage 3`) so you **eliminate silent numerical pollution first, verify and deepen the science second, polish structure/provenance and compress bloat third, and edit natural prose last**. Reviewers run blind via `run_workflow` with **zero message passing** and a **0-token Python pre-flight linter** ([preflight_lint.py](./scripts/preflight_lint.py)).

**Boundary vs. `idea-novelty-screen`:** Use `idea-novelty-screen` for rapid pre-code Kill-Card screening (1-page verdict + 2-sentence Referee #2 objection). Use `scientific-report-review` for full code/manuscript auditing, full multi-point Referee #2 pre-mortems, and Stage 0–3 publication gates.

## Pipeline Architecture (Zero Cross-Talk)

```text
STAGE 0: Code-to-Math & Fail-Loud Gate (HARD GATE before `sbatch` & Stage 1)
  ──► `code_math_auditor` (type=`self` read-only + <=5 fast `--smoke`/`pytest` cmds)
  Pass condition: `ALIGNED_FAIL_LOUD` & `p0_p1_count == 0` (if shell blocked, Main Agent runs `--smoke`)
        │
        ▼
STAGE 1A: Offline Parallel Blind Science-Validity Trio (1-3 rounds max, zero cross-talk)
  ──┬──► `baseline_killer` (`research`, loads `baseline-killer-audit`)
    ├──► `theory_mechanism_critic` (`research` — proof soundness, scaling, invariants, failure modes)
    └──► `savings_origin_auditor` (`research`, loads `savings-origin-audit` — 3-bucket ledger & residual survival)
        │
        ▼  [COMPOSITE STAGE 1A GATE: `CLEAN_PASS` OR `PASS_WITH_SCOPE_TRIM` (blocks on `HARD_BLOCK_COLLAPSED`)]
STAGE 1B: Online Strategy, Live Novelty & Pivot Red-Team (anchored to `savings_origin_auditor` verified `residual_survival` ledger)
  ──► `supervisor_strategist` (`self` — direct live recent web/arXiv search)
        │
        ▼  [If `supervisor_strategist` proposes candidate Pivots: 1-round blind Pivot Red-Team Mini-Pass (`self` read-only + live `search_web`)]
           -> Audits each Pivot vs. cheapest baseline, Stage 1A constraints & subfield search (`SURVIVES_RED_TEAM` | `VIABLE_WITH_PATCH` | `NEEDS_FRESH_SCREEN` | `DROP_PIVOT`)
        │
        ▼
STAGE 2 (Optional Manuscript Side-Product — Lean 3-Pillar Computational-Paper Audit):
  ──┬──► [Pillar 1 — Skimmability & Narrative]
    │      `structure_narrative` (+ 0-token `lint_storyflow_load`)
    │      `average_reader` (`flash`, automatic 2-pass Main-blind-to-SI skimmer, advisory)
    ├──► [Pillar 2 — Provenance, Main<->SI Spec Sync & Citations]
    │      `reproducibility_code` (+ `.bib`/`.log` lint + `verify_citations.py` arXiv/Crossref check)
    │      `claims_definitions` (3-way epistemic separation & Main<->SI spec sync)
    │      `student_reviewer` (opt-in Stage 2A via `reviewers`, strict offline sequential zero-lookahead sophomore derivation/definition & forward-reference audit, advisory)
    │      `clarity_main_auditor` + `clarity_si_auditor` (opt-in Stage 2 via `reviewers`, loads `manuscript-clarity-audit` — dual-pass Main + SI supervisor clarity & compiled-PDF layout audit, blocking on `Fix`/`Author check`/`highest_priority`)
    └──► [Pillar 3 — Compression & Triage]
           `conciseness_editor` (Main+SI cut/merge/demote/archive, anti-ping-pong safe)
        │
        ▼  [HARD GATE: Proceed to Stage 3 ONLY after Stages 0, 1, and 2 are resolved]
STAGE 3 (Optional Decoupled Polish — opt-in only):
  ──► `grammar_humanizer` (default Stage 3); `prose_style` & `figures_refs_format` opt-in via `reviewers`
  ──► Main Agent applies strictly meaning-preserving word edits (zero numbers/equations/cite keys altered)
```

## Reference Guides (Read On Demand)
- **Full `Args`, stage table & JSON recipes:** [workflow-args-and-recipes.md](./references/workflow-args-and-recipes.md)
- **Ground rules & 4-stage output rubrics:** [ground-rules-and-rubric.md](./references/ground-rules-and-rubric.md)
- **Stage 0 white-box gate:** [code-math-alignment](../code-math-alignment/SKILL.md)
- **Stage 1A baseline gate:** [baseline-killer-audit](../baseline-killer-audit/SKILL.md)
- **Stage 1A savings-origin & budget gate:** [savings-origin-audit](../savings-origin-audit/SKILL.md)
- **Stage 1A/1B domain supervision & novelty rubric:** [stage1-domain-supervision-guide.md](./references/stage1-domain-supervision-guide.md)
- **Stage 2 scientific writing guide:** [supervisor-writing-guide.md](./references/supervisor-writing-guide.md)
- **Stage 2 opt-in supervisor clarity & SI layout audit:** [manuscript-clarity-audit](../manuscript-clarity-audit/SKILL.md)
- **Stage 3 grammar & AI-tell guide (`academic-humanizer`, MIT):** [academic-humanizer-guide.md](./references/academic-humanizer-guide.md)

---

## Step 1: Select Stage, Mode, and Inputs

1. **Choose the stage** (default order: `stage0 → stage1a → stage1b → stage2 → stage3`):
   - **`stage0`**: Required before ANY `sbatch` / HPC job or Stage 1 review whenever executable code is present. Pass source files, configs, tests, and cluster scripts in `extra_files` (plus equations/draft in `report`). If `stage0_gate.execution_status == "blocked_by_permission"`, **the Main Agent MUST run the `< 10 s` local `--smoke` and `pytest` commands directly** before declaring Stage 0 passed.
   - **`stage1a`**: Runs the offline parallel blind trio **`baseline_killer` + `theory_mechanism_critic` + `savings_origin_auditor`** with strict exclusion fences (zero cross-talk, max 3 rounds). Evaluates the **Composite Stage 1A Gate**: `CLEAN_PASS` (`closed=true`) or `PASS_WITH_SCOPE_TRIM` (`can_advance_to_stage1b=true` — `savings_origin_auditor` confirms `SCOPED_MIXED_ORIGIN` survival with zero ledger P0s while flagging localized scope/parity trims) clears advancement to Stage 1B; `HARD_BLOCK_COLLAPSED` blocks Stage 1B until collapsed claims, hidden-ledger P0s, mathematical invalidities, or missing baselines are resolved.
   - **`stage1b`**: Runs **`supervisor_strategist`** with 2–4 live `search_web` queries anchored to `savings_origin_auditor`'s verified `residual_survival` ledger (passed automatically in combined `stage1`, or via `stage1a_ledger` in standalone `stage1b`). Whenever `supervisor_strategist` proposes candidate Pivots, `review_panel.py` automatically runs a bounded 1-round blind **Pivot Red-Team Mini-Pass** against Stage 1A derived constraints before finalizing Stage 1B.
   - **`stage2`** *(default = 2A + 2B together; `stage2a` / `stage2b` standalone)*: Pass both Main Text and SI in `report` plus `.bib`/manifests in `extra_files` and optional `length_budget`. When running `stage2b` standalone after Stage 2A edits, pass the Stage 2A review via `protected_requirements` so `conciseness_editor` never cuts protected facts/provenance (zero Stage 2A ping-pong).
   - **`stage3`**: **Hard Gate** — warn and stop if unresolved Stage 0, Stage 1, or Stage 2 essential science gaps exist. Pass optional `doc_type`, `target_venue`, and `voice_sample`.
2. **Choose the mode (`review` vs. diff-scoped `recheck`)**:
   - In `recheck` mode, **prefer passing `git_ref` (e.g. `"HEAD~1"`) or `diff_file` plus `previous_review`** instead of full `original_report` blobs. This cuts recheck tokens ~50–70% and enforces the **universal P0/P1 freeze** (reviewers verify prior open P0/P1 items + diff regressions only, stopping once `stage_gate.total_p0_p1_count == 0`).

---

## Step 2: Launch `run_workflow`

Call `run_workflow` with `ScriptPath` resolved to `./scripts/review_panel.py` relative to this `SKILL.md` directory, and `Args` matching [workflow-args-and-recipes.md](./references/workflow-args-and-recipes.md). (Optional gitignored `local_config.yaml` and `local_overlay.md` at `.agents/skills/` or the skill suite root are loaded automatically when present.)

`review_panel.py` automatically:
1. Runs the 0-token pre-flight linter (`preflight_lint.py`) and attaches scoped `file:line` hits to `code_math_auditor`, `structure_narrative`, `reproducibility_code`, `prose_style`, `figures_refs_format`, `grammar_humanizer`, and `conciseness_editor` (optionally run `python ./scripts/verify_citations.py refs.bib manuscript.tex` before Stage 2 to verify arXiv/Crossref DOIs).
2. Routes `code_math_auditor` (`self`, read-only `--smoke`/`pytest`), `supervisor_strategist` & Stage 1 Pivot Red-Team (`self`, read-only live `search_web`), and all other reviewers (`research`, strict read-only).
3. Assigns each reviewer a lean per-role JSON schema, runs a bounded 1-round blind **Pivot Red-Team Mini-Pass** whenever Stage 1/1B proposes candidate Pivots, and returns `stage_gate` (`total_p0_p1_count`, `ready_to_advance`), `stage0_gate`, `stage1a_gate`, and `pivot_red_team`.

**Non-Antigravity Hosts (Claude Code / OpenAI Codex):** `review_panel.py` uses Antigravity's `run_workflow`. On Claude Code or Codex, run `python ./scripts/preflight_lint.py` and `python ./scripts/verify_citations.py` directly via shell, or export exact per-reviewer prompts and JSON schemas for your host's native subagents via `python scripts/export_panel.py export --workflow review --stage <stage> ...` (and evaluate the fail-closed gate with `export_panel.py gate`).

---

## Step 3: Main-Agent Verification, Synthesis & Stage-Gated Editing

1. **Verify before reporting:** Cross-check findings against actual source files; discard false positives; deduplicate overlapping points across reviewers; in Stage 1/1B, never recommend `DROP_PIVOT`, treat `NEEDS_FRESH_SCREEN` strictly as an unvetted lead requiring a fresh blind Stage 1 / Day-0 screen (`skip_pivot_red_team=true`) before coding, clear only `SURVIVES_RED_TEAM` or strictly scope-trimmed `VIABLE_WITH_PATCH` for direct piloting, and when 0 Pivots clear directly, include the compact 4-bullet **Design-Space Constraints** box (strictly necessary conditions, colleague-safe tone, no unvetted 4th Pivot); in `stage2`/`stage2b`, execute `tier1_prose_only` trims before `tier2_table_or_script_refactor`, keep at least one compact Main-Text clause for every honest limitation/bound, and never delete an SI table marked `must_generate_before_cutting` until its replacement CSV is emitted and verified on disk.
2. **Synthesize** using the exact headings in [ground-rules-and-rubric.md](./references/ground-rules-and-rubric.md), obeying all 8 ground rules (never invent scientific content; use `[AUTHOR: ...]` slots; cite exact locations/quotes; assign strictest justified verdict in `recheck`).
3. **Stage-gated editing policy:**
   - **Stages 0, 1, 2:** Review-only on manuscript prose by default. Apply code fixes in Stage 0 or strictly mechanical LaTeX/typo fixes in Stage 2 only when explicitly requested by the user (and never alter scientific meaning).
   - **Stage 3 (science already fixed):** Apply `grammar_humanizer`'s verified, strictly meaning-preserving word edits (grammar, clause splitting, AI-tell & em-dash removal) while keeping evidence-tied hedging, passive voice where appropriate, `"we"`, formal definitions, equations, numbers, and citation keys **100% verbatim**. Confirm integrity explicitly after editing.
4. **Output:** Present the synthesized review in chat (or save to `reports/review_<stage>.md` for clean diff-scoped rechecks) and state clearly whether the work is cleared for the next gate (`Stage 0 → Stage 1A → Stage 1B → Stage 2 → Stage 3`).
