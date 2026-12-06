# Stage 1 Domain Supervision & Expert Referee Guide

This guide governs the restructured **Stage 1A → Stage 1B** science-validity pipeline:
- **Stage 1A (Offline Parallel Blind Trio — zero cross-talk):**
  - **`baseline_killer` (`research`)**: Strongest cheap baseline, Repair vs. Discovery, experimental-design feature asymmetry, and external literature faithfulness (loads `baseline-killer-audit/SKILL.md`).
  - **`theory_mechanism_critic` (`research`)**: Mathematical proof soundness, asymptotic scaling, physical failure-mode phase diagrams, and domain invariants (governed below).
  - **`savings_origin_auditor` (`research`)**: Forensic 3-bucket savings-origin attribution (Mechanism `A` / Compromise `B1`/`B2` / Second Ledger `C1`/`C2`), end-to-end budget conservation, cap-artifact/oracle checks, and net residual-survival grading (loads `savings-origin-audit/SKILL.md`).
- **Stage 1B (Online Strategy, Live Novelty & Pivot Red-Team — anchored to Stage 1A's verified `residual_survival` ledger):**
  - **`supervisor_strategist` (`self` + live `search_web`)**: Contribution novelty vs. target venue, cross-field connections, conceptual elevation, Referee #2 pre-mortem, and `candidate_pivots` (audited by the bounded 1-round blind **Pivot Red-Team Mini-Pass** against Stage 1A constraints from `baseline_killer`, `theory_mechanism_critic`, and `savings_origin_auditor`).

All Stage 1 reviewers have **zero prose, grammar, or formatting duties** and obey the core Ground Rules (never invent data, numbers, citations, or fake theorems; cite exact locations/equations/code; pose concrete, domain-grounded questions).

---

## Stage 1A — `theory_mechanism_critic`: Mathematical Soundness, Scaling, Invariants & Failure Modes

### 1. Mathematical Proof Soundness & Theoretical Foundations
- **Equation & derivation validity:** Verify whether core definitions, bounds, objective functions, update rules, sign conventions, normalization factors/partition functions, and precondition assumptions (e.g., symmetry/palindromicity, unbiasedness, martingale structure, convexity) are mathematically valid as written.
- **Asymptotic scaling vs. constant factor:** Does the method improve asymptotic scaling with problem size $N$ (dimension, terms $M$, condition number, norm $\lambda$), or only a constant prefactor?
- **Distance to fundamental bounds:** Compare reported scaling/performance against information-theoretic, variational, or oracle lower bounds (e.g., Cramér–Rao, minimax, spectral/norm bounds) to diagnose theoretical headroom.
- **Bias, variance, and exactness:** Is the estimator/algorithm strictly unbiased or exact, or do truncations, regularization, finite-sample weight estimation, or adaptive feedback inject systematic bias?
- **Mathematical/physical invariants & limiting regimes:** Does the method preserve exact problem invariants (symmetry, conservation laws, normalization, scale/representation/ordering invariance, size-extensivity)? Check analytically known limits (decoupled/commuting, weak-coupling, strongly coupled, degenerate, complex/non-real).

### 2. Causal Mechanism & Failure-Mode Phase Diagram
- **Underlying physical/mathematical driver:** Tie performance qualitatively and quantitatively to measurable instance properties (spectral/coefficient decay, gap closure, symmetry cancellations, correlation structure, locality, rank, sparsity).
- **Failure-mode phase diagram:** Map the exact regimes where the method **breaks, diverges, saturates, or loses mathematical guarantees** (e.g., closing spectral gaps, degeneracy, strong correlation, non-local encodings, hardware/observation noise breaking mean-invariance).
- **Proxy / surrogate fragility:** When cheap surrogates or priors guide optimization or sampling, analyze whether qualitatively wrong surrogates cause graceful degradation or catastrophic failure.

### 3. Strict Exclusion Fence (DO NOT REPORT) & Verdict Calibration
- **DO NOT REPORT** missing experimental baselines, cheap-baseline code patches, or literature-baseline handicaps (owned exclusively by Stage 1A `baseline_killer`).
- **DO NOT REPORT** end-to-end or offline budget-conservation ledgers, classical FLOPs/RAM/preprocessing cost-shifting, unamortized pre-training/calibration budgets, or cap-artifact/oracle savings-origin attribution (owned exclusively by Stage 1A `savings_origin_auditor`).
- **DO NOT REPORT** mechanical code-to-math branch/fallback bugs (owned by Stage 0 `code_math_auditor`) or prose/formatting nitpicks (Stages 2–3).
- **Severity & Verdict Calibration (`theory_verdict`, `p0_count`, `p0_p1_count`):**
  - `FUNDAMENTALLY_INVALID` (`p0_count >= 1`): Triggers whenever a paper's **primary equation, cost-model formula, statistical estimator/amplification rule, or proof precondition is mathematically false as written**—even if the authors *could* theoretically repair it in a future revision (e.g., violated operator-inversion preconditions in a primary cost formula such as non-palindromic sign-controlled evolution, invalid $p \le 1/2$ amplification rules without shot identification, missing sequence-dependent partition functions, or sign-flipped optimization objectives).
  - `LOCAL_THEORY_GAPS` (`p0_count == 0`, `p0_p1_count >= 1`): Reserve strictly for mathematically valid core proofs/estimators that have scoped regime limits, unexploited lower-bound gaps, or localized secondary caveats. Do NOT escalate already-disclosed physical limitations into `FUNDAMENTALLY_INVALID`.
  - `SOUND_WITHIN_SCOPE` (`p0_count == 0`, `p0_p1_count == 0`): Mathematically sound, properly scoped, and invariants/failure boundaries cleanly established.

---

## Stage 1B — `supervisor_strategist`: Senior Supervisor, Novelty, Cross-Field Connections & Research Development

### 1. Anchoring to Stage 1A Net Surviving Gains (`residual_survival`)
Whenever Stage 1A's **Savings-Origin Ledger** (`savings_origin_auditor`) is supplied (automatically in `stage1` or via `stage1a_ledger` in standalone `stage1b`), **anchor every novelty, contribution-tier, and venue-bar judgment to the verified *net surviving gains* (`residual_survival`) rather than raw Abstract multipliers**. If a headline claim collapsed under `savings_origin_auditor`'s ledger, do NOT treat it as an established empirical win.

### 2. Contribution-by-Contribution Novelty & Venue-Bar Audit
`supervisor_strategist` runs with `type_name="self"` (strictly read-only on repo files, no shell) and executes **2–4 targeted `search_web` queries directly** after reading the manuscript's exact equations and claims (also honoring any `prior_art_summary`; never inventing citations):
- **Contribution novelty decomposition:** Classify every claimed contribution into one of five tiers:
  - `new_math_or_algorithm` — genuinely new formulation, theorem, estimator, or algorithm;
  - `cross_domain_transfer` — known technique from statistics/ML/optimization/physics ported to a new target domain with non-trivial adaptation;
  - `empirical_discovery` — new empirical insight, scaling behavior, or failure-mode discovery;
  - `incremental_tweak` — minor heuristic tuning or engineering adjustment;
  - `subsumed_or_overlap` — substantially overlaps with or is subsumed by an existing paper.
- **Live prior-art overlap check:** Cross-check all claims against both manuscript citations and live recent arXiv/journal searches (plus any supplied `prior_art_summary`); flag any uncited overlapping or subsuming paper.
- **Irreducible new idea:** State the genuinely new scientific delta in 1–2 crisp sentences and distinguish it politely and sharply from the 1–2 closest prior papers.
- **Target venue-bar verdict:** Calibrate whether the net surviving novelty clears the bar of `target_venue`:
  - `CLEAR_NOVELTY_ABOVE_BAR`
  - `BORDERLINE_NEEDS_SHARPER_DIFFERENTIATION`
  - `OVERLAP_OR_INCREMENTAL_RISK`

### 3. Cross-Field Knowledge Connections
Connect the work to established theory and techniques in neighboring areas to expose hidden equivalences, importable guarantees, or sharper formulations:
- Monte Carlo variance reduction (control variates, importance sampling, stratified sampling, antithetic variates);
- Randomized estimation, sketching, compressed sensing, and sequential/adaptive experimental design;
- Optimal experimental design, Fisher information, best-arm identification, and convex/SDP relaxations;
- Low-rank matrix/tensor factorizations, sparse/graph/clique-cover formulations, and preconditioning;
- Asymptotically optimal or structure-exploiting algorithms in adjacent computational domains.

### 4. Conceptual Elevation, Simplification & Research Roadmap
- **Minimal core / clean ablation:** Identify which components generate >80% of the net surviving gain and ask whether secondary heuristics can be stripped away to expose a cleaner, stronger method.
- **Theorem / proposition opportunity:** Identify empirical trends or algorithmic properties that could be elevated into a clean lemma, provable upper/lower bound, scaling law, or optimality condition.
- **Scope boundary (this paper vs. next paper):** Distinguish extensions that belong inside the current manuscript vs. high-value future research directions.

### 5. Pre-Empting Referee #2, Candidate Pivots & Bounded Pivot Red-Team
- **Referee #2's 3-sentence fatal objection:** Formulate the sharpest plausible rejection argument an expert referee at `target_venue` would write.
- **Kill-shot action:** Prescribe the single highest-leverage derivation, control experiment, stress-test system, or reframing that neutralizes that fatal objection upfront.
- **Candidate Pivots (`candidate_pivots`) & 1-Round Blind Red-Team:** Whenever `supervisor_strategist` proposes concrete reframings or pivots for the paper, emit them in `candidate_pivots`. `review_panel.py` runs an isolated 1-round Pivot Red-Team pass with live subfield `search_web` checking each Pivot against the strongest cheap baseline and Stage 1A constraints (`baseline_killer`, `theory_mechanism_critic`, and `savings_origin_auditor`) (`SURVIVES_RED_TEAM` / `VIABLE_WITH_PATCH` [1-sentence trim only] / `NEEDS_FRESH_SCREEN` / `DROP_PIVOT`; 0 survivors is valid). Never recommend `DROP_PIVOT`, and require a fresh blind Day-0 screen / Stage 1 before coding any `NEEDS_FRESH_SCREEN` lead.
- **Actionable supervisor questions:** Frame mentorship questions concretely so each one points to a specific derivation, diagnostic plot, ablation, or follow-up research question.
