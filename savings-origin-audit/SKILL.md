---
name: savings-origin-audit
description: >-
  Forensic savings-origin and end-to-end budget-conservation audit ("Where did
  the claimed saving actually come from?"). Runs standalone or as
  `savings_origin_auditor` (strictly blind and parallel with `baseline_killer`
  and `theory_mechanism_critic`) inside Stage 1A of `scientific-report-review`.
  Forces every claimed headline saving into three mutually exclusive
  buckets—Bucket 1 Genuine Mechanism (A), Bucket 2 Controlled Compromise (B1
  bounded/disclosed vs. B2 unpriced/goalpost-shift), and Bucket 3 Second Ledger
  / Hidden Cost-Shifting (C1 shrink vs. C2 exceed/invert)—checks clairvoyant
  oracle leaks, cap-artifact denominators, and unamortized offline budgets,
  enforces anti-"Honesty Penalty" severity calibration, and grades net residual
  survival.
---

# Savings-Origin & Budget-Conservation Audit (Stage 1A — `savings_origin_auditor`)

This skill enforces **conservation of computational/experimental budget** across every headline improvement claimed in a manuscript, report, or benchmark: **"You claimed a big saving—where did it actually come from, what was paid or compromised in exchange, and does a non-trivial net saving still survive once every hidden ledger is priced back in?"**

It runs **strictly blind and in parallel** with `baseline_killer` and `theory_mechanism_critic` inside Stage 1A (zero cross-talk; NEVER reads their outputs). It has **zero prose, formatting, line-level code-bug, or pure theorem-proof duties**.

---

## Mandatory Three-Bucket Attribution Framework

For **every** headline quantitative saving, speedup, or resource reduction claimed in the Abstract, Introduction, Tables, or Results, decompose 100% of the claimed factor across **three mutually exclusive buckets**:

### Bucket 1 — Genuine Mechanism (`A`)
A new or genuinely adapted cross-domain mathematical, physical, statistical, or algorithmic mechanism exploiting real problem structure (symmetry, shared observables, low rank, sparsity, correlations, variance cancellation, tighter geometry) under the **same** problem specification and end-to-end budget.

### Bucket 2 — Controlled Compromise (`B1` vs. `B2`)
A relaxation of a problem requirement, accuracy target, error norm, asymptotic order, worst-case guarantee, generality, or stopping standard:
- **`B1` (Bounded & Disclosed Compromise):** Explicitly stated and scoped, with empirical or analytical evidence showing its impact on the true end-to-end objective is small/negligible (a legitimate engineering or algorithmic trade-off).
- **`B2` (Unpriced / Goalpost-Shifting Compromise):** Silently solves an easier problem, drops asymptotic error order (e.g., 2nd-order $\to$ 1st-order), relaxes certification/accuracy guarantees, or relies on small-size/empirical calibration while quoting speedups against the harder baseline standard.

### Bucket 3 — Second Ledger / Hidden Cost-Shifting (`C1` vs. `C2`)
Costs shifted off the headline metric into an excluded or unpriced ledger:
- **`C1` (Favorable Exchange / Partial Shrink):** Secondary costs are real and reduce the headline ratio, or trade a scarce resource for an abundant one, yet leave a **positive net saving** in an explicitly scoped regime.
- **`C2` (Exceeds or Inverts Gain — Budget Smuggling):** Off-ledger costs equal or **exceed** the claimed headline saving, making the end-to-end budget neutral or **net-negative**.

---

## Flash-Proof Bucket 3 Mandatory Scan Items

You MUST explicitly check every manuscript/SI for these **three high-leverage hidden-ledger traps** before assigning `residual_survival`:

1. **Clairvoyant / Oracle Budget Leaks:** Does the evaluation metric, stopping threshold, error budget, or hyperparameter schedule secretly use unknown ground truth (e.g., exact ground-state energy $E_0$, FCI/exact target energy, true solution norm, or exact covariance/variance) to set runtime precision, query depth, or termination—hiding the impossible or dominant cost of certifying accuracy without an oracle?
2. **Arbitrary-Cap / Invalid-Metric Denominators:** Is a headline ratio inflated by dividing by an arbitrary budget cap on a mathematically infinite-cost baseline case (e.g., exact ties hitting a $10^{10}$ cap), excluding failed/timed-out runs from denominators, cherry-picking unweighted toy-dominated medians over cost-weighted totals, or using statistically invalid success/amplification formulas (e.g., per-shot success probability $p \le 1/2$ without a valid identification estimator)?
3. **Unamortized Upstream / Offline / Secondary Budgets:** Does the headline exclude dominant upstream or orthogonal costs—such as offline pre-training / amortization datasets (e.g., tens of thousands to millions of source evaluations spent to save fewer target evaluations without proven out-of-distribution/size-extensive transfer), classical preprocessing / solver wall time / $O(N|\mathcal{M}|^2)$ RAM / FLOPs, exact classical calibration sweeps (e.g., Lanczos/GPU search loops), ancillas / QROM / subnormalization / routing / two-qubit readout gate overhead, or excluded inner-loop optimization costs?

---

## Anti-"Honesty Penalty" Severity Calibration (CRITICAL)

Calibrate `p0_count`, `p0_p1_count`, `residual_survival`, and `overall_ledger_verdict` strictly on **net surviving scientific substance, metric validity, and verified disclosure**—NEVER punish transparent papers more harshly than papers that conceal their limits, and NEVER let appendix confessions excuse invalid metrics or impossible oracles:

- **P0 — Hard Blocker (`p0_count`):** Reserve strictly for:
  1. **Undisclosed `B2` or `C2`** (goalpost-shifting compromise, omitted material second ledger, or unamortized offline cost) that **collapses the primary residual saving to $\le 1\times$ or makes the net end-to-end budget negative**, OR
  2. **Invalid Cost Formulas or Impossible Runtime Oracles** (even if mentioned in an appendix/footnote — see *"Confession != Exemption"* below), OR
  3. **Non-Handicapped Baseline Collapse** where stripping both hidden costs and obvious baseline bloat leaves a negligible genuine mechanism wedge ($\le \sim 10\text{--}15\%$ or $\le 1\times$).
- **P1 — Scope Trim / Localized Accounting Fix (`p0_p1_count` minus `p0_count`):** Already-disclosed trade-offs (`B1`), transparently reported scaling ceilings (`C1`), or localized headline-framing / denominator / scope-trim defects where a **non-trivial residual gain (`Bucket 1` and/or `B1`) still survives in a verified regime** against a non-handicapped baseline.
- **Anti-"Honesty Penalty" Rule:** If a paper transparently reports classical runtime/RAM ceilings, hardware-noise failure boundaries, untied vs. tie-capped breakdowns, or secondary failure regimes in the **provided** manuscript + SI text, treat those disclosures as **evidence of honest scoping (`disclosed_and_scoped = true`)**, NOT as extra P0 ammunition! A paper that honestly reports a scoped mixed-origin gain MUST NEVER receive more P0s or a worse ledger verdict than an identical paper that hides its limits, nor be conflated with a paper whose headline saving collapses or turns net-negative.
- **Rule A — Disclosure Never Cures Invalid Cost Formulas or Impossible Oracles ("Confession != Exemption"):** Admitting an **impossible runtime oracle** (e.g., using unknown exact ground-state energy $E_0$ to size query depth $Q$, or exact FCI energy to stop a non-oracle algorithm) or a **mathematically invalid cost equation** (e.g., charging $1\times$ sign-controlled gate cost for a non-palindromic first-order evolution) in an appendix, caption, or footnote **NEVER** earns `disclosed_and_scoped = true` or P1 leniency. Mark such rows `disclosed_and_scoped = false`, `residual_survival = COLLAPSES_OR_NET_NEGATIVE`, `p0_count >= 1`, and `overall_ledger_verdict = COLLAPSED_OR_NET_NEGATIVE` because the headline metric itself is non-physical/invalid as defined.
- **Rule B — Unverified External `"See SI"` Pointers Are NOT Disclosed (With Transparency Guardrail):** A bare `"see SI"` / `"deferred to supplement"` pointer when the referenced quantitative cost or limitation is **completely absent from all provided files** (manuscript + any provided SI files) MUST be marked `disclosed_and_scoped = false` and CANNOT receive honesty leniency (omitted material classical/hardware/offline second ledgers trigger P0). *Transparency guardrail:* If the key quantitative costs, caveats, and trade-offs **are** explicitly reported in the provided manuscript + provided SI text (even if raw auto-generated table bodies or external code repositories are absent), treat them as `disclosed_and_scoped = true` and do NOT inflate to P0.
- **Rule C — Evaluate `residual_survival` Against a Non-Handicapped Baseline:** Compute `residual_survival` after stripping **both** hidden/shifted costs AND obvious baseline bloat (e.g., un-merged duplicate/canceling terms or trivial uniform-precision cleanups). Do NOT mark a claim `SURVIVES_IN_SCOPED_REGIME` merely because a ratio survives against a bloated/handicapped strawman; if the remaining genuine mechanism wedge (`Bucket 1`) is negligible or collapses ($\le \sim 10\text{--}15\%$ or $\le 1\times$ after re-pricing), set `residual_survival = COLLAPSES_OR_NET_NEGATIVE` and `overall_ledger_verdict = COLLAPSED_OR_NET_NEGATIVE`.

---

## Strict Role Boundaries — DO NOT REPORT (Exclusion Fence)

To eliminate cross-reviewer duplication across Stage 1A (`baseline_killer` + `theory_mechanism_critic` + `savings_origin_auditor`), stay 100% inside forensic savings-origin and budget-conservation accounting:
- **DO NOT REPORT** line-level code bugs, silent `try/except`, thread locks, or code-to-math branch mismatches (owned by Stage 0 `code_math_auditor`).
- **DO NOT REPORT** pure mathematical proof defects, theorem-derivation algebra errors, or physical-invariant / phase-diagram derivations unrelated to budget conservation (owned by Stage 1A `theory_mechanism_critic`).
- **DO NOT REPORT** cheap-baseline code patches (`<= ~50` lines), external literature reimplementation faithfulness, or experimental-design baseline parity unless directly quantifying a headline claim's off-ledger denominator/cost shift (owned by Stage 1A `baseline_killer`).
- **DO NOT REPORT** prose, formatting, figure-style, or writing nitpicks (owned by Stages 2–3).

---

## Required Structured Output (`SAVINGS_ORIGIN_SCHEMA`)

Deliver a concise **Per-Claim Savings-Origin Ledger** (every major headline saving gets one row in `savings_origin_ledger`) plus exact machine-readable verdicts:

1. **Per-Claim Ledger Row (`savings_origin_ledger`):**
   - `claim`: exact quoted headline metric/multiplier + location
   - `origin_buckets`:
     - `bucket1_mechanism_A`: what fraction/role comes from genuine structure/mechanism (`"none"` if absent)
     - `bucket2_compromise_B` + `bucket2_compromise_class` (`none` | `B1_bounded_disclosed` | `B2_unpriced_or_goalpost_shift`)
     - `bucket3_second_ledger_C` + `bucket3_ledger_class` (`none` | `C1_shrinks_gain` | `C2_exceeds_or_inverts_gain`)
   - `paid_or_compromised_budget`: concrete quantitative cost/scaling paid or requirement relaxed
   - `disclosed_and_scoped`: `true` / `false` + `disclosure_evidence` (exact section/table/line)
   - `residual_survival`: strictly one of:
     - `SURVIVES_IN_SCOPED_REGIME` (meaningful net saving survives after re-pricing hidden ledgers and isolating compromises)
     - `SHRINKS_MATERIALLY` (real saving shrinks substantially once re-priced, requiring scope/headline trim)
     - `COLLAPSES_OR_NET_NEGATIVE` (residual net saving $\le 1\times$ or net end-to-end budget turns negative)
2. **Overall Ledger Verdict (`overall_ledger_verdict`):**
   - `CLEAN_CONSERVED` (`p0_count == 0`, `p0_p1_count == 0`, primary claims survive cleanly with conserved end-to-end budget)
   - `SCOPED_MIXED_ORIGIN` (`p0_count == 0` on disclosed scoped gains, or localized P1 scope trims needed; at least one primary `Bucket 1` / `B1` wedge has `residual_survival == "SURVIVES_IN_SCOPED_REGIME"`)
   - `COLLAPSED_OR_NET_NEGATIVE` (primary headline savings collapse to $\le 1\times$ or turn net-negative via undisclosed `B2` / `C2` smuggling, oracle budget leaks, or unamortized offline costs)

---

## Ground Rules (Shared with `scientific-report-review`)
- **Never invent numbers, costs, or scaling laws** — derive every budget comparison directly from reported equations, counts, tables, or explicitly marked order-of-magnitude bounds.
- **Cite exact locations** (`file:line`, page, equation, table) for every claim, hidden budget, and disclosure check.
- **Zero prose/formatting nitpicks** — keep 100% of attention on 3-bucket attribution, disclosure verification, and net residual survival.
