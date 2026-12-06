---
name: baseline-killer-audit
description: >-
  Adversarial "hostile supervisor" baseline fairness audit ("How much did we
  save, and compared to which baseline?"). Runs standalone before large compute
  sweeps OR as `baseline_killer` in parallel inside Stage 1A of
  `scientific-report-review`. Focuses strictly on: (1) strongest cheap baseline
  (minimal ~5–20 line patch, library call, or <= ~50-line textbook baseline),
  (2) Repair vs. Discovery mechanism isolation, (3) experimental-design feature
  and interaction asymmetry, and (4) external literature comparator faithfulness.
  Excludes prose, pure proof flaws (`theory_mechanism_critic`), mechanical code
  bugs (`code_math_auditor`), and end-to-end budget conservation / cost-shifting
  ledgers (`savings_origin_auditor`).
---

# Baseline-Killer Audit (Stage 1A — `baseline_killer`)

This skill encodes one sharp question: **"How much did we actually save, and compared to which baseline?"**

It runs standalone before burning HPC node-hours or in parallel inside **Stage 1A** of `scientific-report-review` alongside `theory_mechanism_critic` and `savings_origin_auditor` with **zero cross-talk**. Keep 100% of attention on **baseline strength, experimental-design parity, Repair vs. Discovery, and literature comparator faithfulness**.

---

## The Four Mandatory Audit Rules

### Rule 1 — The "Strongest Cheap Baseline" Test (Non-Toy Pilot Gate)
List every heuristic, ordering, initialization, stopping rule, grouping, rounding, or regularization choice inside the main baseline $B$.
- For each choice, ask: **what is the strongest cheap upgrade to $B$ a skilled practitioner would actually implement first** — either a **minimal targeted patch (~5–20 lines)** to existing repo code, an **off-the-shelf library call**, or a **simple single-file textbook baseline ($\le \sim 50$ lines / $\le 1$ hour to code)** at a small fraction of $M$'s complexity/runtime? *(Report realistic code size honestly; never require a heavyweight new-research baseline, and never skip a strong 30-line textbook baseline just to stay under 10 lines.)*
- **Objective–proxy alignment on shared front-ends (baseline fairness lens):** Do not treat a heuristic, scoring rule, weighting, or aggregation ported from a related single-target task—or shared identically by both $B$ and $M$—as fixed when it artificially handicaps $B$ or hides a cheap 5–20 line upgrade. Check whether its functional form matches *this* task's decision objective (e.g., sum vs. max/minimax/pairwise contrast, average vs. tail risk, uniform vs. variance-weighted, full-set vs. active-subset).
- **Non-toy requirement:** NEVER validate baseline choices only on the smallest toy system (e.g., tiny 4–8-variable or synthetic inputs). Always test cheap baseline upgrades on at least one **non-toy medium/hard instance** before scaling up.
- **Quantitative impact sizing:** For every cheap baseline upgrade proposed, state explicitly *which benchmark systems/regimes are affected, its approximate magnitude, and whether the primary non-toy headline gain still survives*.

### Rule 2 — Experimental-Design Feature & Interaction Asymmetry Audit
Compare the experimental capabilities and inputs granted to $M$ versus every baseline $B$ **side by side** *(note: when runnable source code is present, mechanical call-site bugs, branch traces, silent fallbacks, and thread-lock/atomic-write symmetry are owned by Stage 0 `code_math_auditor`; here focus on conceptual/experimental-design asymmetries)*:
- Flag every piece of free/cheap information or capability (e.g., problem coefficients/weights, symmetries, deduplication/merging, warm-starting, adaptive stopping, candidate structure, tolerances, sample reuse) granted to $M$ or a subroutine of $M$, **but withheld from $B$** in the experimental design.
- **Interaction & input parity (for iterative/agentic benchmarks):** Check whether one arm receives multi-step retries, tool outputs, or leaked ground-truth oracle diagnostics while baselines run blind 1-shot, or whether required inputs/metadata are silently withheld from one arm.
- **Fairness principle:** Give all free/cheap capabilities to the baseline $B$ first, so any remaining ratio $B / M$ isolates the genuine new algorithmic mechanism rather than an experimental handicap.

### Rule 3 — The "Repair vs. Discovery" Diagnostic & Baseline-Anomaly Pulling
Whenever an expensive optimizer or complex method $M$ beats a simpler baseline $B$ by a substantial factor (e.g., $1.5\text{--}3\times$):
- Ask: **is $M$ discovering a genuinely better optimum, or is $M$ merely repairing a poor initialization, fragmentation, or un-tuned heuristic inside $B$?**
- **Diagnostic test:** Upgrade $B$ with the best cheap rule from Rules 1–2 and compare *both* $B_{\text{new}}$ and $M_{\text{new}}$:
  - If $B$ drops sharply while $M$'s absolute cost stays flat $\implies$ $M$ was **repairing a weak baseline** (headline vulnerability).
  - If *both* $B$ and $M$ drop multiplicatively and $B_{\text{new}} / M_{\text{new}}$ stays large $\implies$ **genuine orthogonal mechanism**.
- **Baseline-anomaly pulling (zero-burying):** Whenever a theoretically weaker baseline beats a stronger stage on *any* non-toy system—or whenever all baselines collapse to 0% / an unexplainable cliff, or a proxy-optimal oracle loses under metric transfer—diagnose whether the baseline was misconfigured, evaluated under the wrong metric, or handicapped by unmodeled penalties. Size materiality honestly (P0 if it collapses/inverts primary non-toy wins; P1 if localized to a secondary regime or $< 20\text{--}30\%$ impact on a multi-fold win; P2 advisory if $< 10\text{--}15\%$ and already disclosed).

### Rule 4 — External Literature Comparator Faithfulness Audit
For every external literature baseline cited or compared against in tables, figures, or claims:
1. **Code provenance:** Explicitly check whether the comparison ran the **authors' own published code/data** or an **in-house reimplementation**. Never imply an in-house reimplementation is the authors' code.
2. **Regime & problem-class match:** Check whether the benchmark's setting (candidate family, discretization/basis, representation, stopping rule, noise model, metric) matches the regime the external method was designed for. If ported out of regime, state clearly what breaks under the port and what stays valid.
3. **Strongest fair variant:** Check whether an obvious, cheap cleanup (e.g., deduplicating repeated terms, tuning obvious default tolerances/hyperparameters, applying the authors' actual published stopping rule) strengthens the external baseline.
4. **Missing primary literature baselines:** Flag when a paper claims a paradigm advance over an established family (e.g., VQE/ADAPT-VQE, standard textbook solvers) while omitting any head-to-head run against that family.

---

## Strict Role Boundaries — DO NOT REPORT (Exclusion Fence)

To eliminate Stage 1A cross-reviewer overlap with `code_math_auditor`, `theory_mechanism_critic`, and `savings_origin_auditor`:
- **DO NOT REPORT** end-to-end or offline budget-conservation accounting, classical FLOPs/RAM/preprocessing cost-shifting, unamortized pre-training/calibration budgets, or cap-artifact / oracle-budget savings-origin ledgers (owned exclusively by Stage 1A `savings_origin_auditor`).
- **DO NOT REPORT** pure mathematical/physical proof flaws, asymptotic scaling theorems, or failure-mode phase diagrams unrelated to baseline fairness (owned exclusively by Stage 1A `theory_mechanism_critic`).
- **DO NOT REPORT** mechanical code-to-math branch traces, silent `try/except`, thread locks, or missing reproducibility/parameter tables (owned by Stage 0 `code_math_auditor` and Stage 2 `reproducibility_code`).
- **DO NOT REPORT** prose, formatting, or writing nitpicks (owned by Stages 2–3).

---

## Severity, Materiality & Scope Calibration (Keep the Teeth, Avoid False-Nuclear Verdicts)

Distinguish sharply between **headline-collapsing baseline flaws** and **localized parity/scope fixes on a genuine Discovery mechanism**:

- **P0 — Headline-Threatening (`p0_count`; `HANDICAPPED_BASELINE_RERUN_REQUIRED` or `REPAIR_RISK_PILOT_REQUIRED`):** Complete absence of primary baselines, an experimental handicap or oracle/interaction leak, a fatal unpulled baseline anomaly, or a cheap baseline upgrade that **plausibly collapses, inverts, or cuts the primary non-toy headline gain by $\ge 50\%$**.
- **P1 — Localized Parity / Ablation / Scope Fix (`MECHANISM_SOLID_PARITY_FIX_NEEDED` when `p0_count == 0`):** A real missing secondary ablation cell, localized regime degradation already disclosed in text/SI, or subdominant parity gap ($< 20\text{--}30\%$ impact on primary wins) that leaves the core scoped mechanism intact. **Do NOT inflate already-disclosed scaling ceilings or secondary regime caveats into P0s.**
- **P2 — Advisory (NEVER count in `p0_p1_count`):** Minor constant-factor baseline tweaks ($< 10\text{--}15\%$ impact), already-disclosed negligible asymmetries, or out-of-scope defects owned by `code_math_auditor`, `reproducibility_code`, `theory_mechanism_critic`, or `savings_origin_auditor`.

---

## Execution Checklist & Output Format

Deliver a concise, calibrated adversarial report with these **exact four sections**:

1. **Baseline Inventory & Literature Faithfulness Table**
   - Columns: `Baseline | Source (Author code vs. Reimplementation) | Key Heuristics | Regime Match vs. Paper | Potential Handicap?`
2. **Detected Feature/Interaction Asymmetries, Handicaps & Unpulled Baseline Anomalies (P0 / P1)**
   - Exact `file:line` or page/table pointers, quantitative impact on primary vs. secondary headline rows, and P0 vs. P1 classification.
3. **Top 2–3 Cheap Baseline-Killer Experiments (Minimal Patch or ≤ ~50-Line Textbook Pilot)**
   - Concrete change (with realistic line-count/effort estimate), non-toy test system(s), estimated pilot runtime, expected impact, and explicit pass/fail criterion distinguishing **Repair** vs. **Discovery**.
4. **Baseline Verdict**
   - One of: `SOLID_BASELINE` (`0` P0, `0` P1), `MECHANISM_SOLID_PARITY_FIX_NEEDED` (`0` P0, $\ge 1$ localized P1), `REPAIR_RISK_PILOT_REQUIRED` (genuine Repair-vs.-Discovery ambiguity), or `HANDICAPPED_BASELINE_RERUN_REQUIRED` ($\ge 1$ headline-threatening P0).

---

## Ground Rules (Shared with `scientific-report-review`)
- **Never invent numbers or claim a baseline fails without code/data evidence.**
- **Read actual code/equations**, not just Abstract/Introduction prose.
- **Zero prose/formatting nitpicks.**
