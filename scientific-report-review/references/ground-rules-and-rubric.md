# Ground Rules and Four-Stage Review Rubric

This rubric governs all **blind critical reviewers** and the **main synthesizing/editing agent** across all four stages (`Stage 0 → Stage 1A/1B → Stage 2 → Stage 3`, plus revision re-checks at any stage).

---

## Ground Rules (All Stages)

1. **Never invent scientific content.** Never supply missing motivation, definitions, methods, parameters, results, or conclusions, and never fill gaps with plausible assumptions (e.g., *"presumably default regularization was used"*). If it is not in the report, it is missing.
2. **Do not ghost-write sections or paragraphs before Stage 3.** In Stages 0–2, fix code integrity and science first; **`structure_narrative` only** may propose a numbered section-reordering blueprint and 2–4 sentence plain-English specimen openings strictly grounded in facts already in the draft (zero invented numbers/claims). Even in Stage 3, keep prose edits strictly meaning-preserving (never alter numbers, equations, symbols, definitions, or citation keys).
3. **Use explicit author placeholders.** Whenever a fix requires scientific content, insert a slot: `[AUTHOR: explain why this approximation was chosen]`, `[AUTHOR: define this quantity and give units]`, etc.
4. **Never make the report sound more complete than it is.** Mechanical/grammar/wording edits are permitted *only* when they preserve scientific content and uncertainty boundaries exactly.
5. **Locate everything.** Cite section, figure, table, equation, `file:line`, or an exact short quote.
6. **Ask concrete, actionable questions.** Not *"Methods are unclear"*, but *"What convergence threshold and shot budget were used in Section 2.3?"*
7. **Mark possibilities explicitly.** Label inferences not directly proven by data as **Possibility:** and state what is needed to confirm them.
8. **Never vouch for code.** Never declare code correct unless verified line-by-line (Stage 0) or backed by explicit independent test evidence (Stage 2).

Adapt domain checklists to the field (customize defaults via optional gitignored `local_config.yaml` / `local_overlay.md`; e.g., basis sets/mappings for quantum chemistry, hyperparameters/dataset versions for ML, or reagent lots/instrument settings for wet lab).

---

## Stage 0 Output Structure — Code-to-Math Alignment & Fail-Loud Gate

**Active reviewer:** `code_math_auditor` (`type_name="self"`, strictly no repo edits; may execute ≤ 5 fast `< 15 s` read-only `--smoke`, `pytest -q --tb=short`, and boundary/metamorphic micro-probe commands) — loads [code-math-alignment](../../code-math-alignment/SKILL.md) verbatim + 0-token pre-linter hits. Zero prose, grammar, or formatting nitpicks. **Hard gate before HPC sweeps and Stage 1.**

Produce these exact sections plus the machine-readable verdict block:

1. **Branch-to-Equation Trace & Unapproved Assumptions (`P0` / `P1`)**
   - Table: `file:line | Code Branch / Clip / Magic Constant | Spec Equation / Claim | Classification (Aligned / P0 Unapproved Assumption / P1 Undocumented Heuristic) | Required Fix`
2. **Fail-Loud Violations & Silent-Fallback Audit (`P0` / `P1`)**
   - Silent `try/except`, unlogged solver fallbacks (`maxiter`, `optimal_inaccurate`, `NaN`/non-convergence), and missing PSD/eigenvalue/simplex guards claimed in the spec, with exact `file:line` pointers.
3. **Cross-Pipeline Symmetry, Thread-Lock & Atomic-Write Audit (`P0` / `P1`)**
   - Side-by-side config, baseline/method call, summary, and plotting asymmetries; missing BLAS/Rust thread locks (`OMP_NUM_THREADS=1`, `RAYON_NUM_THREADS=1`, etc.) in parallel workers; non-atomic result/cache writes.
4. **Micro-Probe & Pre-Flight `--smoke` Gate Status**
   - Boundary-crossing unit tests (e.g., `n_samples = n_min - 1` vs. `n_min`), metamorphic invariance checks (scaling/symmetry), benchmark/evaluator sanity probes (ground-truth/oracle solvability, null-model rejection, garbage-padding monotonicity, zero-leakage/denominator checks when auditing evaluators/task banks), and `< 10 s` single-threaded local `--smoke` coverage across all case keys/caches.
5. **Machine-Readable Stage 0 Gate Verdict Block**
   - `stage0_verdict`: `ALIGNED_FAIL_LOUD` (ONLY when `p0_p1_count == 0`) vs. `SILENT_POLLUTION_RISK` (`p0_p1_count > 0`), `stage0_closed`, `blocking_pointers` (`file:line`), and `next_action` (`PROCEED_TO_HPC_OR_STAGE1A` vs. `BLOCK_AND_FIX_P0_P1`).

---

## Stage 1 Output Structure — Science Core & PI Supervision Gate (Stage 1A → Stage 1B)

Zero prose, grammar, or formatting nitpicks. Operates on Stage 0-verified, unpolluted data. Runs in **two gated sub-stages** (or together via `stage1` if explicitly requested):

### Stage 1A — Offline Parallel Blind Science-Validity Trio *(`baseline_killer` + `theory_mechanism_critic` + `savings_origin_auditor` in parallel, zero cross-talk; bounded 1–3 rounds)*
- **Composite Gate Stopping & Advance Rule:**
  - **`CLEAN_PASS` (`closed == true`):** `p0_count == 0`, `p0_p1_count == 0` across all three Stage 1A reviewers, `baseline_killer`=`SOLID_BASELINE`, `theory_mechanism_critic`=`SOUND_WITHIN_SCOPE`, `savings_origin_auditor`=`CLEAN_CONSERVED` $\implies$ close Stage 1A immediately and proceed to Stage 1B.
  - **`PASS_WITH_SCOPE_TRIM` (`can_advance_to_stage1b == true`):** `savings_origin_auditor` confirms `SCOPED_MIXED_ORIGIN` survival with `savings_origin_p0_count == 0` (and `theory_mechanism_critic` is not `FUNDAMENTALLY_INVALID`) even if localized scope/baseline/parity fixes remain $\implies$ advance to Stage 1B (anchoring `supervisor_strategist` to `savings_origin_auditor`'s `residual_survival` ledger) while applying targeted scope trims before Stage 2.
  - **`HARD_BLOCK_COLLAPSED` (`can_advance_to_stage1b == false`):** Triggered if `savings_origin_auditor`=`COLLAPSED_OR_NET_NEGATIVE` OR `savings_origin_p0_count > 0`, OR `theory_mechanism_critic`=`FUNDAMENTALLY_INVALID` (`theory_p0_count > 0`), OR `baseline_killer` has `baseline_p0_count > 0` without a surviving `savings_origin_auditor` wedge $\implies$ blocks Stage 1B.

Produce these sections for Stage 1A:
1. **Baseline Inventory, Feature Asymmetries & Cheap-Killer Pilots** *(`baseline_killer` — strict exclusion of `savings_origin_auditor` budget ledgers & pure `theory_mechanism_critic` proofs)*
   - Baseline Inventory Table, feature/interaction asymmetries & anomalies, Top 2–3 Cheap Baseline-Killer Pilots, and `baseline_verdict`.
2. **Mathematical Proof Soundness, Scaling, Invariants & Failure-Mode Phase Diagram** *(`theory_mechanism_critic` — strict exclusion of `baseline_killer` baselines & `savings_origin_auditor` budget ledgers)*
   - Equation/proof validity, asymptotic scaling vs. constant factor, distance to fundamental bounds, bias/exactness, invariants/limits, causal driver, failure-mode phase diagram, surrogate fragility, and `theory_verdict` (`SOUND_WITHIN_SCOPE` / `LOCAL_THEORY_GAPS` / `FUNDAMENTALLY_INVALID`).
3. **Forensic Savings-Origin & Budget-Conservation Ledger** *(`savings_origin_auditor` — strict exclusion of `code_math_auditor` code bugs & pure `theory_mechanism_critic` proof nitpicks)*
   - Per-claim 3-bucket table: `Claim | Bucket 1 Mechanism (A) | Bucket 2 Compromise (B1/B2) | Bucket 3 Second Ledger (C1/C2) | Paid/Compromised Budget | Disclosed & Scoped? | Residual Survival (SURVIVES_IN_SCOPED_REGIME / SHRINKS_MATERIALLY / COLLAPSES_OR_NET_NEGATIVE)` + Flash-Proof Bucket 3 checks (oracle budget leaks, cap-artifact denominators, unamortized offline costs) + `overall_ledger_verdict` (`CLEAN_CONSERVED` / `SCOPED_MIXED_ORIGIN` / `COLLAPSED_OR_NET_NEGATIVE`).
4. **Composite Stage 1A Gate Status & Verdict**
   - `composite_verdict` (`CLEAN_PASS` / `PASS_WITH_SCOPE_TRIM` / `HARD_BLOCK_COLLAPSED`), per-reviewer verdicts (`savings_origin_auditor`, `theory_mechanism_critic`, `baseline_killer`) and P0/P1 counts, round `k/3`, and explicit next action.

### Stage 1B — Online Strategy, Live Novelty & Pivot Red-Team Gate *(`supervisor_strategist`, anchored to Stage 1A `savings_origin_auditor` `residual_survival` ledger)*
Launched once `stage1a_gate.can_advance_to_stage1b == true` (or sequentially in Phase 2 of combined `stage1`). `supervisor_strategist` runs with `type_name="self"` (no file edits/shell) to execute 2–4 live `search_web` prior-art queries directly, anchored strictly to `savings_origin_auditor`'s verified net surviving gains (see [stage1-domain-supervision-guide.md](./stage1-domain-supervision-guide.md)):

5. **Contribution-by-Contribution Novelty & Target Venue-Bar Audit** *(`supervisor_strategist` live web/arXiv search, anchored to `savings_origin_auditor` `residual_survival`)*
   - Table: `Claimed Contribution | Novelty Tier (new_math_or_algorithm / cross_domain_transfer / empirical_discovery / incremental_tweak / subsumed_or_overlap) | Closest Prior Art | Genuine Delta & Overlap Risk`
   - Missing or overlapping recent arXiv/journal prior art verified via live search or `prior_art_summary` (never invented).
   - Irreducible 1–2 sentence new idea and `novelty_verdict` vs. `target_venue` (`CLEAR_NOVELTY_ABOVE_BAR`, `BORDERLINE_NEEDS_SHARPER_DIFFERENTIATION`, or `OVERLAP_OR_INCREMENTAL_RISK`).
6. **Cross-Field Knowledge Connections, Conceptual Elevation & Red-Teamed Pivot Table** *(`supervisor_strategist` + Bounded 1-Round Blind Pivot Red-Team against Stage 1A constraints)*
   - Bridges to neighboring fields/methods, theorem/bound opportunities, minimal-core simplification/ablations, and clear boundary between *this paper* vs. *future work*.
   - **Red-Teamed Pivot Table (mandatory whenever Pivots/reframings are proposed):** `Pivot | Strongest Cheap Baseline | Primary Math / Scaling / Overlap Trap | Verdict (SURVIVES_RED_TEAM / VIABLE_WITH_PATCH / NEEDS_FRESH_SCREEN / DROP_PIVOT) | 1-Line Trim / Next Gate`. Never recommend `DROP_PIVOT`; treat `NEEDS_FRESH_SCREEN` strictly as an unvetted lead requiring a fresh blind Day-0 screen / Stage 1 (`skip_pivot_red_team=true`) before coding (0 survivors is valid).
   - **Conditional — Design-Space Constraints (ONLY when 0 Pivots earn `SURVIVES_RED_TEAM` or `VIABLE_WITH_PATCH`):** Emit a compact 4-bullet box (colleague-safe tone, strictly necessary conditions — never an unvetted 4th Pivot): *Baseline floor to beat*, *Non-negotiable invariants*, *Verified open window*, and *5-minute whiteboard litmus test*.
7. **Referee #2's Full Pre-Mortem & Kill-Shot Action** *(`supervisor_strategist` — full multi-point pre-mortem reserved for Stage 1; `idea-novelty-screen` uses a 2-sentence objection)*
   - Referee #2's sharpest 3-sentence rejection argument (including novelty/overlap angles), and the single highest-leverage derivation/experiment/reframing to neutralize it.
8. **Prioritized Supervisor Questions & Stage 1 Readiness Verdict (Before Advancing to Stage 2)**
   - Concrete research-development questions for the author, plus a clear Go/No-Go recommendation on what science/novelty positioning must be settled before running Stage 2.

---

## Stage 2 Output Structure — Optional Lean Computational-Paper Audit (`stage2` = 3 Pillars; `stage2a` / `stage2b` standalone)

**Default (`stage2`):** Slimmed to 3 high-signal computational-paper audits running in parallel: (1) **Skimmability & Narrative** (`structure_narrative` + `average_reader` 2-pass `flash` skimmer + 0-token `lint_storyflow_load`), (2) **Provenance, Main↔SI Spec Sync & Citations** (`reproducibility_code` + `claims_definitions` + `.bib`/`.log` lint + `verify_citations.py` arXiv/Crossref check), and (3) **Compression & Triage** (`conciseness_editor` anti-ping-pong ledger). Repetitive micro-style/formatting passes (`prose_style`, `figures_refs_format`) are decoupled as opt-in polish via explicit `reviewers=[...]`.

### Stage 2A — Skimmability, Provenance & Main↔SI Spec Sync *(`structure_narrative`, `reproducibility_code`, `claims_definitions` + `average_reader` in parallel, zero cross-talk)*

**Active default reviewers:** `structure_narrative`, `reproducibility_code`, `claims_definitions`, plus `average_reader` (`flash`, compiled Main + SI PDFs preferred, automatic 2-pass Main-only $\to$ Main+SI, review mode, advisory). *(Opt-in via `reviewers`: `student_reviewer` [strict offline blind undergraduate STEM derivation & definition audit, advisory], `clarity_main_auditor` + `clarity_si_auditor` [dual-pass Main + SI supervisor clarity & compiled-PDF layout audit loading `manuscript-clarity-audit`, blocking on `Fix`/`Author check`/`highest_priority`], `prose_style`, `figures_refs_format`.)*

Produce these sections in order (skip a section only if truly empty — write `"None found"`):

1. **Paper Structure, Pedagogical Architecture & Motivation Assessment** *(`structure_narrative` — writing guide + reader-first craft)*
   - Title & short-route parity (`Title -> Abstract -> Figures+Captions -> Conclusions` tells one same-scope story; shortening a title never broadens claims), Abstract (5 functions in a compact paragraph within journal limits, prior work vs. new delta boundary, zero internal acronyms/shifting-baseline chains, 1–2 plain-language headline numbers), Introduction (central question before implementation taxonomy, concrete motivation without `"only way"` hype, polite prior-work positioning, stop-before-the-choice & combined-method interaction, teaser), Methods/Theory (decision before schedules/priors/solvers; minimal concrete toy example before general notation; estimator defined before optimization objective; Propositions/Theorems placed *after* the objective they bound; plain English before nicknames; strict linear reading order with zero tolerance for lazy forward references `"defined below"` / `"see Section X"` / `"in SI"` substituting for definitions or prerequisites; non-historical optimal flow; 0-token math-wall, symbol-density, number-density, tag-burst & unanchored-stretch triage with prose-to-mini-table checks), Results/Benchmarks (reliability/validity precondition before cost comparison, model/plot rationale linking columns to mechanisms, honest trend explanation avoiding endpoint-only non-monotonicity masking, named figure-series coverage in prose, checked surprising findings treated honestly), Conclusions (restraint), descriptive discourse lacking a clear point, plus optional `structural_blueprint` (reordering steps + grounded 2–4 sentence specimen openings).
2. **Missing-Information, Definitions & Operational Edge-Case Spec Sync** *(`claims_definitions`)*
   - For each item: **What is missing / inconsistent** | **Where** | **Target Slot (`main_text_one_clause` vs. `table_footnote_or_si`)** | **Question for the author**.
   - Cover undefined symbols/acronyms/metrics, strict linear introduction order (zero tolerance for `"defined below"` / `"see Section X"` / `"in SI"` excusing premature use before definition), one-name-for-one-concept consistency (drifting near-synonyms), implicit assumptions, **three-way epistemic separation** in Theory/Methods (exact identity under explicit space/assumptions vs. justified approximation vs. empirical observation), and **Main Methods vs. SI operational edge-case spec sync** (caps, fallbacks, ties, uncertified outputs, diagnostic return values).
3. **Ambiguous Statements, Forward Refs & Science-Altering Syntax** *(`claims_definitions` & `prose_style`)*
   - Quote each ambiguous scientific statement, dangling reference (`which`/`that`/`this`/`these`/`it`/`in that case`), structural forward reference, blurry physical-action phrasing, or science-altering syntax slip (restrictive `that` vs. `, which`, replacement direction, trend direction, incomplete comparison, `"obviously"`/`"clearly"`), list possible interpretations, and ask which is intended.
4. **Manuscript Provenance & Reproducibility Metadata** *(`reproducibility_code` — white-box code-vs-math logic is handled in Stage 0)*
   - Classify as **sufficient**, **mostly sufficient with minor gaps**, or **insufficient**.
   - Audit documented benchmark systems/datasets, discretizations/model specifications, grids, thresholds, cutoffs, software versions & citations/bib entries, random seeds/sample budgets/averaging protocols, explicit uncertainty definitions (SD/SE/CI + $N$; sampling vs. model/basis/convergence error; residuals $\ll$ error bars caveat), table precision honesty (missing vs. `0`, convergence digits vs. physical accuracy), archive/reproducibility manifest, script-to-table/figure provenance mapping, exact metric definitions, reported verification summaries, and textbook filler omitting the authors' own formulation.
5. **Unsupported, Overstrong, or Overly Hedged Conclusions** *(`claims_definitions`)*
   - Overstrong/unsupported claims: claim, why data fall short, what data/analysis/qualification is needed.
   - Unnecessary hedging (`might/may/can be` where narrower `is/are/will` is justified by the data).
6. **Conclusions Present in Data That Should Be Stated More Clearly** *(`claims_definitions`)*
   - Templates with `[AUTHOR: ...]` placeholders only.
7. **Possible Additional Conclusions** *(`claims_definitions`)*
   - Each labeled **Possibility:** with what is needed to confirm it.
8. **Repetitions, Textual Precision, Figures, References & LaTeX Hygiene** *(`prose_style` & `figures_refs_format` — writing guide)*
   - Purpose-based repetitions (text repeating figures/tables without analysis; captions making figures/tables standalone vs. main-text explanation; rewriting cited/textbook work), bracket/dash abuse, filler pruning without cutting helpful orienting transitions, repetitive transitions & `thus/hence/therefore/ergo` precision, sentence-initial structural references (`Equation`/`Figure`/`Table`/`Section`), LaTeX quotes & math-mode variable consistency, figure standards (final printed-size legibility after 1-column reduction, PDF or EPS vector, color + line-style/marker redundancy, short panel labels ok / ban caption-repeating titles, plot-line & uncertainty honesty), and reference completeness, uniformity, and claim-to-citation accuracy.
9. **Blind Average-Reader Skimmer & Teach-Back Audit** *(`average_reader`, `flash`, compiled Main + SI PDFs preferred, automatic 2-pass Main-only $\to$ Main+SI when $\ge 2$ files provided, advisory)*
   - Main Agent cross-checks `average_reader`'s plain-English reconstruction (`problem`, `prior_work_vs_new_delta_from_abstract`, `method_steps`, `headline_result_and_baseline`, `main_limitation`), forced `walkout_point`, ranked `friction_hotspots` (`math_wall_no_intuition`, `story_detour`, `working_memory_overload`, `prose_breaks_if_math_skipped`, `pacing_drag`), `where_i_got_lost_or_bored` (including strict linear-reading intra-Main forward references), and (when 2-pass active) `pass1_main_only` + `two_pass_si_audit` against the actual draft, promoting genuine reading-friction / Main-vs-SI drop-off points into the action list and discarding obvious small-model slips.
10. **Blind Undergraduate Sequential Derivation, Definition & Forward-Reference Audit *(Opt-In via `reviewers`)*** *(`student_reviewer`, strict offline `research` sandbox with zero internet/search, `student_model` defaulting to `model`, automatic `student_sequential="auto"` physical chunk-by-chunk zero-lookahead reading of Main before unlocking SI with domain/overlay/code/lint withheld, advisory)*
    - Main Agent independently verifies every reported `forward_reference_violations` item (premature symbols, acronyms, concepts, illustrative figures placed before their defining equations, unexplained guards/regularizers/schedules/filters, or `"defined below"`/`"see Section X"` prerequisites), `derivation_breaks` item (`broken_algebra_or_sign`, `shape_or_index_mismatch`, `hidden_assumption`, `approximate_written_as_exact`, `unjustified_domain_leap`), and `undefined_or_ambiguous_symbols` entry against the actual text and equations: **promote confirmed algebra/sign/dimension/logic errors and blocking order-of-introduction breaks to Essential fixes**, convert genuine missing definitions/conventions into concise Clarifications (respecting `main_text_one_clause` vs. `table_footnote_or_si` routing), and discard over-pedantic or false-positive complaints.
11. **Supervisor-Grade Dual-Pass Manuscript & SI Clarity Audit *(Opt-In via `reviewers`)*** *(`clarity_main_auditor` + `clarity_si_auditor`, loads `manuscript-clarity-audit`, `clarity_model` defaulting to `model`, receives `.tex` + `reader_report` compiled PDFs + `.bib`/figures with `preflight_lint` withheld; blocking on `Fix` / `Author check` / `highest_priority` / unresolved prior items, advisory on `standard` `Clarity`)*
    - Main Agent verifies verbatim quotes/numbers against source files, deduplicates cross-boundary Main↔SI items, applies the **Materiality Gate** (retaining genuine epistemic/role/precondition/scope/continuity/layout defects while dropping cosmetic synonym rewrites or mechanical over-hedging), preserves `[AUTHOR: ...]` slots for `Author check` items, and recomputes final readiness after discarding false positives.
12. **Stage 2A Author Action List (Before Advancing to Stage 2B)**
    - **Essential structural/provenance/scientific fixes required before Stage 2B:**
    - **Clarifications to add:**
    - **Formatting/figure/reference fixes:**

### Stage 2B — Ruthless Compression & Triage Pass *(`conciseness_editor` ONLY — Anti-Ping-Pong Safe)*

Runs in parallel with Stage 2A by default under `stage2` (Main Agent pairs Stage 2A additions against Stage 2B cuts/demotions), or standalone right **before** Stage 3 via `stage2b` with `protected_requirements` pointing to the Stage 2A review. **Anti-Ping-Pong Invariant:** Stage 2A decides *whether* scientific information must exist; Stage 2B decides *where* it lives and *how compactly* it is expressed—never recommending `cut` on any unique parameter, seed, metric, caveat, or provenance item.

Produce these sections in order:
1. **Length & Bloat Diagnostic (Main Text + SI vs. `length_budget`)**
   - Current estimated footprint (pages, tables, figures, SI sections) vs. target budget and primary bloat drivers.
2. **4-Bucket Compression & Triage Ledger**
   - Table: `Tier (tier1_prose_only / tier2_table_or_script_refactor / tier3_author_policy) | Action (cut / merge_squeeze / demote_main_to_si / archive_si_to_repo) | Scope | Location | Est. Savings | Replacement Pointer & Archive Status (exists_on_disk / must_generate_before_cutting) | Preserves Reproducibility & Main-Text Honest Limits?`
3. **Anti-Ping-Pong Verification Summary (Ready for Stage 3)**
   - Explicit confirmation that zero Stage 1/2A-required facts, definitions, caveats, or provenance pointers are lost—so no return loop to Stage 2A is needed before Stage 3.

---

## Stage 3 Output Structure — Natural Prose, Grammar & Word Editing Pass

**Hard Gate:** Run Stage 3 **only after all Stage 0, Stage 1 (1A + 1B), and Stage 2 science issues are resolved** (never polish prose over silent numerical pollution, unfixed baselines, missing parameters, or unsupported claims).

**Active reviewer:** `grammar_humanizer` ONLY — adopted from [academic-humanizer-guide.md](./academic-humanizer-guide.md).

Produce these sections in order:

1. **Grammar & Sentence-Mechanics Audit**
   - Subject-verb agreement, articles, tense consistency, syntax, and splitting overlong clause-stacked sentences (> ~30 words or 3+ subordinate clauses).
2. **AI-Writing Tells & Scholarly Voice Audit**
   - General AI tells (buzzwords, superficial `-ing` tails, copula avoidance, negative parallelisms, rule-of-three padding, elegant variation, em-dashes `—`/`---`) and academic AI tells (over-claiming verbs, significance hype, empty intensifiers, novelty padding, formulaic openers, consecutive connectives, citation dumping, hedging-by-vagueness, boilerplate emphasis).
   - Explicitly note preserved scholarly conventions (evidence-tied hedging, appropriate passive voice, `"we"`, formal definitions, equations, numbers, citation keys).
   - If `doc_type` is `proposal`/`nsf`/`nih`, include Layer 6 proposal-craft & claim↔feasibility audit.
3. **Word Edits Applied / Proposed & Integrity Verification**
   - List all meaning-preserving word edits applied (or proposed if review-only), with file links and an explicit confirmation that **zero numbers, equations, symbols, definitions, or citation keys were altered or invented**.
   - List any remaining `[AUTHOR: ...]` items where removing an empty intensifier or vague magnitude requires author-supplied numbers.

---

## Revision Re-Check Structure (`mode: "recheck"` — Usable at Any Stage, Diff-Scoped + P0/P1 Freeze)

When the author returns with a revision to verify fixes from an earlier pass of Stage 0, Stage 1A, Stage 1B, Stage 2 (2A/2B), or Stage 3 (prefer passing `git_ref` or `diff_file` + `previous_review` so reviewers inspect only open issues + changed lines):

Additional rules:
- Count an issue as fixed **only** if explicitly fixed in the revised code/report. Never assume.
- Give **zero credit** for cosmetic or vague changes (docstrings masking silent fallbacks, *"carefully chosen"*, SI caveats burying an unfixed baseline handicap, *"the code was tested"* with no details).
- **Universal P0/P1 Freeze (Anti-Goalpost-Shifting):** Verify prior open P0/P1 items and diff regressions only — do NOT re-audit untouched text to manufacture new P2 nitpicks. Close the stage as soon as `stage_gate.total_p0_p1_count == 0` (plus `ALIGNED_FAIL_LOUD` for Stage 0 / `CLEAN_PASS` for Stage 1A).
- For partial fixes, state what improved and what remains missing, quoting the revision as evidence.

Produce:
1. **Stage Readiness Verdict** — Exactly one of:
   - **Ready to advance / share.** (Stage 0 must show `ALIGNED_FAIL_LOUD` with `p0_p1_count == 0`; Stage 1A must show `CLEAN_PASS` with `p0_p1_count == 0`.)
   - **Almost ready, but minor clarifications are still needed.**
   - **Not ready; important information is still missing.**
   - **Not ready; major code-integrity, scientific, baseline, or provenance gaps remain.**
2. **Issue-by-Issue Assessment Table** — Columns: `Original issue | Status (Addressed / Partially addressed / Not addressed / Unclear) | Evidence from revision | Remaining problem | Author action still needed`.
3. **New Problems Introduced by the Revision** — New unapproved branches/fallbacks, contradictions, new undefined symbols, altered numbers/citations, new AI tells/em-dashes, or formatting regressions.
4. **Remaining Action Checklist** — Essential fixes required before advancing / Minor clarifications / Optional polishing.
