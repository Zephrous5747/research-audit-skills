---
name: manuscript-clarity-audit
description: >-
  Domain-general dual-pass blind clarity, epistemic-precision, and internal
  consistency audit for scientific manuscripts and Supporting Information (SI).
  Enforces a strict Negative Scope Fence (excluding bibliography, lockfiles,
  log-count reconciliation, and full proof re-derivation) and splits the audit
  into two parallel read-only passes: Pass A (`clarity_main_auditor`) auditing
  Main text, figures, and PDF line-by-line against SI evidence, and Pass B
  (`clarity_si_auditor`) auditing SI prose, captions, tables, and compiled SI
  PDF as a first-class scientific document. Use before submission or advisor
  review to catch object-role slips, conditional-to-general overclaims,
  self-contradictions with own theorems, hidden adverse table cases, SI-internal
  logic/comparator errors, and compiled-PDF layout breaks.
---

# Manuscript & SI Clarity Audit (Dual-Pass Epistemic Precision Gate)

A domain-general, supervisor-grade clarity and consistency audit designed to catch the **sentence-level semantic, role-assignment, epistemic, and compiled-layout defects** that broad multi-purpose reviews miss due to attention crowding ("big-bug capture").

It runs standalone before advisor/journal submission—or as an optional high-precision clarity pass alongside `scientific-report-review` Stage 2—using a **Negative Scope Fence** and **two strictly blind parallel passes** (`clarity_main_auditor` + `clarity_si_auditor`, zero cross-talk).

---

## Architecture (Negative Scope Fence + Main/SI Dual-Pass Split)

```text
User Inputs: Main (.tex/.md + compiled .pdf + Main figures) + Optional SI (.tex/.md + compiled .pdf + SI figures/tables)
        │
        ▼  Negative Scope Fence: EXCLUDE bibliography/DOIs, lockfiles/provenance,
           orphan-file cleanup, global log-count reconciliation, and full proof re-derivation
Main Agent calls `run_workflow` -> `./scripts/clarity_audit.py` (resolved relative to this SKILL.md)
        │
        ├──► Pass A (`clarity_main_auditor`, `research` read-only — auto-skipped on SI-only runs):
        │      Audits Main text, captions, diagram boxes & Main PDF line-by-line across 4 universal lenses;
        │      consults SI ONLY via targeted, claim-anchored lookups (dropped preconditions, theorem
        │      contradictions, mislabeled filters, hidden adverse/weighted-reversal rows in cited SI tables).
        │
        └──► Pass B (`clarity_si_auditor`, `research` read-only — auto-skipped if no SI provided):
               Audits SI prose, captions, tables, flowcharts & compiled SI PDF as a FIRST-CLASS
               scientific document across 6 universal lenses (`.tex` for wording/notation, `.pdf`/figures
               for layout/diagrams); reads Main ONLY for symbol continuity.
        │
        ▼  `clarity_audit.py` emits fail-closed `raw_subagent_gate` (Blocking vs. Advisory + failed_passes)
Main Agent verifies quotes/numbers, deduplicates cross-boundary items, applies the Materiality Gate,
recomputes final `ready_for_submission`, and outputs a prioritized Supervisor Revision Report
```

---

## Mandatory Negative Scope Fence (DO NOT REPORT)

Broad manuscript reviews routinely miss subtle semantic slips because heavy macro-accounting absorbs their attention budget. Both passes MUST treat the following as **explicitly out of scope** (owned by `code-math-alignment`, `scientific-report-review` `reproducibility_code` / `conciseness_editor`, or `verify_citations.py`):
- **DO NOT AUDIT** bibliography completeness, missing DOIs/URLs, or citation formatting;
  - **Factual-accuracy carve-out:** Excluding bibliography/DOI formatting does **NOT** exclude verifying the factual accuracy of prose claims about what a cited method assumes, conserves, or establishes (both passes may consult `bib_files` strictly for this factual check).
- **DO NOT AUDIT** software lockfiles, hardware specs, archive hashes, or script-to-table provenance manifests;
- **DO NOT AUDIT** orphan/unused source files or global cross-log run/trial-count reconciliation (unless a table caption or prose sentence is internally misleading on its own);
- **DO NOT** re-derive multi-step proofs line-by-line or check routine numerical arithmetic unless directly testing a specific prose claim.

Spend **100% of attention** on section-by-section, sentence-level clarity, object-role precision, claim-to-evidence scope, internal logical consistency, and compiled-PDF reading/layout continuity.

---

## Pass A — `clarity_main_auditor` (Main Manuscript & Main Figures)

Walk in reading order through **Abstract $\to$ Introduction $\to$ Methods and Formulation $\to$ Assumptions and Criteria $\to$ Main Figures & Tables $\to$ Results and Claims $\to$ Conclusions** using **targeted, claim-anchored SI lookups** (search/read only the specific SI sections, equations, or tables cited or summarized by Main claims—never read a full long SI linearly before auditing Main; `bib_files` may be consulted strictly for factual claims about cited methods/baselines) across these **four universal lenses**:

### Rule M1 — Object-Role, Resource-Identity & Symbol Precision
Check every prose sentence, equation gloss, table header, caption, and **diagram/flowchart box** (inspecting diagram source/TikZ and compiled figures) for:
- **Object-role mismatches:** assigning a name, verb, or mathematical property to the wrong category of object—e.g., calling a derived observable by the input object's name, describing a transformation/procedure/circuit as if it were the measured observable, conflating a population parameter in an illustrative plot with a realized sample statistic, or conflating *run completion*, *target attainment*, and *formal certification*.
- **Resource-label conflation:** calling sample, query, or operation-count reductions `"speedup"` when wall-clock runtime is a distinct (or slower) resource; conflating **distinct-element counts** with **repeated-occurrence counts** (e.g., claiming a reuse scheme reduces the mathematical set of unique elements when it eliminates redundant evaluation of repeated occurrences).

### Rule M2 — Conditional-to-General & Property-Propagation Precision
Audit Abstract, Introduction, Methods, Results, and Conclusions for passages that:
1. Merge an **exact mathematical identity/invariant** with a **conditional optimization objective or empirical outcome**;
2. Silently promote conservation or bounds on an **intermediate component** into conservation of a **full composite error bound, tail bound, or downstream guarantee**;
3. Drop a **hypothesis, precondition, or comparator restriction** proved in Methods/SI when summarizing the claim in Main;
4. Introduce **conditional vs. unconditional probability ambiguity** in statistical guarantees under resource caps, early stopping, or optional termination ($P(\text{valid} \mid \text{certified})$ vs. $P(\text{invalid certificate issued}) \le \delta$);
5. Replace an **operational exclusion/cap filter** or **empirical target-attainment check** with a broader mathematical label (e.g., calling a cap-filtered subset `"untied"`, or empirical target agreement `"convergence guarantee"`);
6. Misdescribe the **actual optimizer/algorithm** implemented in SI (e.g., conflating a convex problem formulation with a nonconvex solver parameterization, or misstating constraints);
7. Generalize a **simulator-masked crossover** or **limited-model threshold** onto real hardware/practice without its excluded bottlenecks.

### Rule M3 — Internal Self-Contradictions, Adverse-Case Pairing & Protocol Continuity
- **Proof-to-implication self-contradiction:** Test every negative, limitation, or impossibility claim in Results/Discussion/Conclusions against theorems, lemmas, and corollaries established elsewhere in Methods or SI.
- **Mandatory adverse-case pairing & endpoint-only trend check:** Whenever Main quotes a favorable aggregate (median, mean, or typical gain) from a multi-case table, open that underlying table (Main or SI) and check for **sign-reversing (`< 1×` / negative) worst cases** or **weighted-average reversals** that materially qualify the headline—and check whether a reported range is actually two medians across conditions rather than a per-case range. Likewise, whenever prose summarizes a multi-row table via first-to-last endpoints (`"from row 1 to last row, X rises from A to B"`), verify intermediate rows are actually monotonic (not a plateau or dip) and that each system-property column is tied to the downstream mechanism or result it governs.
- **Protocol-variant continuity:** Whenever two variants of a stopping rule, metric, or protocol coexist across experiments, verify that every Main comparison and table column/footnote identifies which variant applies.

### Rule M4 — Concept-Before-Machinery & Main Reading/Layout Economy
- **Abstract & Intro:** Flag stacked parallel method-label lists lacking causal integration, misattached action-object phrasing, or overbroad `"either/or"` summaries of prior work.
- **Methods:** Flag conceptual object distinctions buried inside construction mechanics, and nested loop counters/indices introduced before a plain-English control-flow sequence.
- **Results, Named Figure Series & Main PDF (`manuscript.pdf`):** Flag overloaded multi-comparison paragraphs, single sentences packing 5+ method tags or multi-baseline $\times$ multi-condition ratio matrices better presented as a compact table, and any distinct **named comparison/ablation series plotted in a main figure** that is never interpreted in body prose (not just the caption). Inspect the compiled Main PDF for visual/layout defects (floats splitting clauses mid-sentence, colliding legends, widows, or diagram label overlap).

---

## Pass B — `clarity_si_auditor` (SI as a First-Class Scientific Document)

Most reviews treat the SI as a passive lookup appendix. When SI files are present, `clarity_si_auditor` audits **all SI prose, SI captions, SI tables, SI figures, and the compiled SI PDF** on their own scientific merits (reading Main *only* for symbol/terminology continuity; `bib_files` may be consulted strictly for factual claims about cited/omitted methods) using **explicit modality separation** (`.tex`/source text for exact wording, notation, table bodies, and verbatim quotes; compiled `.pdf` and figure files specifically for layout breaks, float splits, table cramping, and flowchart inspection) and **systematic section-by-section scanning** on long SIs (`> 20` pages: theory/setup/protocol sections first, then results/tables/figures, so middle sections are never skipped) across **six universal lenses**:

### Rule S1 — SI-Internal Logic, Epistemics & Outcome-Status Taxonomy
Flag any SI sentence or caption that:
- Misstates a **positive suboptimality / duality gap** as certifying global optimality;
- Infers **parameter invariance** from a matched-input comparison (acting on the same input removes comparison bias; it does not prove the ratio is invariant to changing the input);
- Misapplies a **standard domain term** to a different physical/mathematical property (e.g., applying an energy-scaling label to an overlap/representation-size failure);
- Conflates **outcome statuses** (e.g., calling a batch with capped/uncertified runs `"complete"` instead of separating *executed/logged*, *reached target*, and *formally certified*);
- Makes an **SI-internal hardware/practical projection** that contradicts a bottleneck caveat stated in the same SI section.

### Rule S2 — Excluded-Comparator & Omitted-Row Justification Fact Check
Locate **every** SI sentence or table caption explaining why a prior method, baseline, or benchmark class was omitted (`"omitted because..."`, `"excluded because..."`). Verify whether the stated technical, symmetry, or conservation reason actually applies to **every** named class/method (checking cited titles/metadata in `.bib` if provided). Flag any lumped, imprecise, or factually questionable exclusion excuse as `Author check`.

### Rule S3 — Cross-Document (`Main -> SI`) & SI-Internal Notation Overloading
Compare Main's symbol definitions against SI sections, tables, and captions. Flag every symbol that silently changes meaning or index domain—especially an **entity-indexed symbol silently reused as a ranked order statistic** before being redefined—as well as incompatible symbols for the same quantity across SI sections.

### Rule S4 — Censored / Failed-Run Denominators & Table-Level Protocol Labels
- **Censored denominators (`Author check`):** Whenever an SI table or figure reports a mean/aggregate metric alongside `< 100%` completion, convergence, or certification, verify whether the caption explicitly defines how failed/non-completing runs enter the mean (excluded vs. counted at stall/stopping horizon)—flagging apparent non-monotonic anomalies where early-stalling failures lower reported means.
- **Protocol & subset transparency:** Verify that every SI table using an alternate protocol/stopping variant states that variant in its own caption (not only in a distant preamble), and verify that column headers accurately reflect the operational exclusion mask.

### Rule S5 — SI Figures, Legends & Flowchart Control Flow
Inspect SI figure PDFs and diagram source code for generic/placeholder cross-references (e.g., `"SI Table"` without a table number), missing definitions for open/special markers or target thresholds, and **flowchart control-flow bugs** (e.g., outer loops bypassing reset/planning stages, cap/failure branches misrouted into success boxes, or missing max-iteration exits).

### Rule S6 — Compiled SI PDF Layout & Decoding Economy (`supplement.pdf`)
Inspect compiled SI PDF pages for severe readability/layout defects: full-page floats interrupting a prose sentence mid-phrase or splitting an enumerated list across sections, cramped multi-value slash-packed cells that should be split, missing reusable protocol/ratio-direction keys across long table blocks, or inconsistent system ordering/ratio polarity across neighboring tables.

---

## Priority Tiering, Three-Way Action Taxonomy & No-Invention Contract

To keep reports crisp, verifiable, and actionable, every finding carries both a **Priority Tier** and an **Action Tag** (mapping to one of six domain-general `section_group` buckets: `abstract_and_introduction`, `methods_and_formulation`, `assumptions_and_criteria`, `results_and_claims`, `si_specific_consistency`, `figures_and_reading_economy`):

1. **Priority Tier:**
   - `highest_priority`: Statements that change scientific meaning, contradict the paper's own proofs/SI, hide sign-reversing adverse results, misstate solver optimality or hardware feasibility, misassign critical mathematical/physical object roles, use false comparator-exclusion excuses, or create severe compiled-PDF breaks.
   - `standard`: Localized clarity repairs, role/notation cleanups, missing secondary qualifications, or table/caption decoding improvements.
2. **Three-Way Action Taxonomy & No-Invention Contract:**
   - `Fix` *(Blocking)*: Wording, scope, logic, role, or layout correction directly supported by the supplied manuscript/SI text.
   - `Author check` *(Blocking)*: **Mandatory** whenever a repair depends on unstated code/script logic, omitted-comparator rationale, censored/failed-run denominators, illustrative plot inputs, or ambiguous authorial intent—tag `Author check` and insert an explicit `[AUTHOR: ...]` slot rather than guessing or inventing content.
   - `Clarity` *(Advisory when `priority="standard"`, Blocking if `priority="highest_priority"`)*: Structural reorganization, explicit upfront definition, reusable protocol key, or reading-economy improvement.

---

## Step 1: Launch `run_workflow` (or Standalone Parallel Subagents)

1. **Antigravity (`run_workflow`):**
   - `ScriptPath`: Resolve `./scripts/clarity_audit.py` relative to this `SKILL.md` directory.
   - `Description`: `"Run dual-pass blind Manuscript & SI Clarity Audit (Main + SI)"`
   - `Args`:
     ```json
     {
       "main_files": ["manuscript.tex", "manuscript.pdf"],
       "si_files": ["supplement.tex", "si_gs_results.tex", "supplement.pdf"],
       "figure_files": ["figures/fig1.pdf", "figures/fig2.tex"],
       "table_files": ["generated/"],
       "bib_files": ["references.bib"],
       "model": "inherit"
     }
     ```
   - Alternatively, pass all document paths in `"report": [...]` and let `clarity_audit.py` auto-split Main vs. SI by filename (`RE_SI_FILENAME` matches `si`, `supp`, `supplement`, `supplementary`, `appendix`, `sm`, plurals such as `supplements.pdf`/`appendices.pdf`, and numbered variants such as `SI1.tex`, `supp2.tex`, `sm1.pdf`; SI-only runs automatically launch Pass B alone, and Main-only runs launch Pass A alone).
   - `bib_files` is exposed to **both** Pass A and Pass B strictly to verify factual claims about cited methods/baselines (never for citation formatting).
   - **Recommended model tier:** `inherit` (strong reasoning model recommended for subtle self-contradictions and semantic role slips).
   - **Recheck mode (`mode="recheck"`):** Supply `previous_review` + `git_ref` or `diff_file` to verify only open items and newly edited lines while retaining each pass's scope boundary and compact lens checklist (anti-goalpost-shifting; diffs exceeding `24,000` chars emit an explicit warning in `diff_warnings`).
2. **Non-Antigravity Hosts (Claude Code / OpenAI Codex / DeepSeek / Kimi):**
   - Export exact per-pass prompts, schemas, and `manifest.json` via `python scripts/export_panel.py export --workflow clarity --main-files <main> --si-files <si> --bib-files <bib> --out-dir .clarity_prompts`, dispatch each prompt as an isolated read-only subagent, and evaluate the fail-closed gate via `python scripts/export_panel.py gate --workflow clarity --manifest .clarity_prompts/manifest.json --results-dir .clarity_results`.
   - Or run directly on DeepSeek / Kimi / any OpenAI-compatible endpoint via `python scripts/run_openai_compat.py run --provider deepseek|kimi --workflow clarity --main-files <main> --si-files <si> --bib-files <bib> --out-dir .audit_clarity`.

---

## Step 2: Main-Agent Post-Processing, Materiality Gate & Final Gate Recomputation

`clarity_audit.py` returns a fail-closed **`raw_subagent_gate`** distinguishing **Blocking** issues (`highest_priority`, `Fix`, `Author check`, unresolved prior items in `recheck` mode [`not_addressed` / `partially_addressed` / `unclear`], or any failed/malformed pass recorded in `failed_passes` $\to$ `AUDIT_INCOMPLETE`) from **Advisory** issues (`standard` + `Clarity`). `ready_before_main_verification` is `true` only when `overall_verdict` is `PASS_CLEAN` or `MINOR_CLARITY_POLISH` (zero failed passes and zero blocking items).

Once `run_workflow` finishes, the Main Agent MUST execute four post-processing steps before finalizing:
1. **Source Verification & Cross-Boundary Deduplication:** Cross-check every quoted anchor, equation/table citation, and `highest_priority` claim directly against source files; discard false positives; merge overlapping Main/SI findings from Pass A and Pass B (retaining the sharper verbatim quote and both Main + SI locations).
2. **Materiality Gate:** Retain genuine scientific, object-role, precondition, scope, self-contradiction, adverse-case, denominator, comparator-fact, continuity, and compiled-layout defects; **drop** cosmetic synonym rewrites, stylistic nitpicks, or mechanical over-hedging that do not materially improve accuracy or comprehension.
3. **Final Gate Recomputation:** After removing discarded false positives and immaterial items, **recompute the final submission readiness verdict**:
   - `AUDIT_INCOMPLETE`: any pass in `failed_passes` (re-run failed pass before clearing);
   - `REVISION_REQUIRED` (`ready_for_submission = false`): one or more verified **blocking** items (`highest_priority`, `Fix`, `Author check`, or unresolved prior item) remain;
   - `MINOR_CLARITY_POLISH` (`ready_for_submission = true`): zero failed passes and zero verified blocking items, with verified **advisory** (`standard` `Clarity`) suggestions listed separately for author judgment;
   - `PASS_CLEAN` (`ready_for_submission = true`): zero failed passes, zero verified blocking items, and zero advisory items.
4. **Deliver a crisp Supervisor Revision Report in this exact structure:**
   - **One-paragraph overall readiness summary** (stating recomputed final verdict & `ready_for_submission`, plus 1 short *"What is already clear"* paragraph preserving genuine strengths).
   - **Highest-Priority Repairs** (top 3–7 meaning-changing bullets linking to numbered items below).
   - **Verified Blocking & Standard Revision Items** grouped cleanly by the six domain-general sections (`section_group`):
     1. *Abstract and Introduction* (`abstract_and_introduction`)
     2. *Methods and Formulation* (`methods_and_formulation`)
     3. *Assumptions and Criteria* (`assumptions_and_criteria`)
     4. *Results and Claims* (`results_and_claims`)
     5. *SI-Specific Consistency* (`si_specific_consistency`)
     6. *Figures and Reading Economy* (`figures_and_reading_economy`)
   - **Advisory Clarity Suggestions** (optional `standard` `Clarity` items clearly separated from blocking repairs when `ready_for_submission` depends on the distinction).
   - For each item: **`[Fix | Clarity | Author check]` — Location (`file:line` / PDF page / Fig / Table) → Short verbatim passage → Why revise → Suggested concrete repair** (using `[AUTHOR: ...]` slots for every `Author check`; never inventing scientific content).
   - **Suggested Revision Sequence** (2–4 sentences ordering meaning-changing repairs before structural/caption polish).

---

## Ground Rules (Shared with `scientific-report-review`)
- **Never invent scientific content, numbers, or rationales** — use `Author check` / `[AUTHOR: ...]` whenever author confirmation is needed.
- **Strictly read-only audit** — never modify manuscript, figure, or repository files during the audit pass.
- **Cite exact locations and verbatim anchors** (`file:line`, PDF page, equation, figure, table) for every item.
- **Respect the Negative Scope Fence** — keep 100% of attention on semantic clarity, role assignment, claim-evidence scope, internal logic, and compiled layout.
