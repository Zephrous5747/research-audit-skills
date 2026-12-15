"""
Dual-pass blind Manuscript & SI Clarity and Epistemic-Precision Audit workflow
(`manuscript-clarity-audit`).

Architecture (strict Negative Scope Fence + parallel Main / SI split, zero cross-talk):
    - Pass A (`clarity_main_auditor`, `research` read-only):
        Audits Main text, equations-as-explanations, captions, diagram boxes, and
        compiled Main PDF line-by-line across 4 universal lenses (Object-Role &
        Resource-Identity; Conditional-to-General & Property Propagation; Internal
        Self-Contradictions, Adverse-Case Pairing & Protocol Continuity;
        Concept-Before-Machinery & Main PDF Layout). Consults SI ONLY to verify
        Main claims, preconditions, theorems, operational filters, and adverse
        rows in cited SI tables.
    - Pass B (`clarity_si_auditor`, `research` read-only — auto-skipped if no SI):
        Audits SI prose, captions, tables, figures/flowcharts, and compiled SI PDF
        as a first-class scientific document across 6 universal lenses (SI-Internal
        Logic & Outcome Taxonomy; Excluded-Comparator Justification Fact Check;
        Main->SI Notation Overloading; Censored Denominators & Protocol Labels;
        SI Figures & Flowchart Control Flow; Compiled SI PDF Layout & Economy).
        Reads Main ONLY for cross-document symbol/terminology continuity.

Expected `Args` (dict passed via run_workflow):
    report (str | list[str]): Optional combined path(s) to Main + SI files
        (auto-split into Main vs. SI by filename when `main_files`/`si_files` omitted).
    main_files (str | list[str]): Explicit Main manuscript path(s) (e.g., `.tex` + `.pdf`).
    si_files (str | list[str]): Optional explicit SI path(s) (e.g., `.tex` + `.pdf`).
    figure_files (str | list[str]): Optional figure/diagram paths (PDFs, TikZ `.tex`, etc.).
    table_files (str | list[str]): Optional generated table body paths or directory.
    bib_files (str | list[str]): Optional `.bib` path(s) exposed to both passes strictly for
        verifying factual claims about cited methods/baselines—NOT bibliography formatting.
    report_text (str): Optional raw inline manuscript text (if no files supplied).
    mode (str): "review" (default) or "recheck" (auto-enabled if `previous_review`,
        `diff_file`, or `git_ref` is supplied).
    previous_review (str): Path or text of prior clarity audit (recheck mode).
    diff_file (str): Optional unified diff file (recheck mode).
    git_ref (str): Optional git ref (e.g. "HEAD~1") for diff-scoped recheck.
    passes (list[str]): Optional explicit subset of passes:
        ["clarity_main_auditor", "clarity_si_auditor"].
    domain (str): Optional research domain label (defaults to "quantitative scientific research").
    target_venue (str): Optional target journal/conference.
    context (str): Optional extra instructions (e.g., blinding exclusions).
    agent_type (str): "research" (default, strict read-only sandbox) or "self".
    model (str): Model tier ("inherit" default, "pro", "flash", "flash_lite").
"""

import json
import re
import subprocess
from pathlib import Path

MAX_DIFF_CHARS = 24000

RE_SI_FILENAME = re.compile(
    r"(?:^|[\W_])(?:si\d*|supp(?:lement(?:ary|s)?)?\d*|appendi(?:x|ces)\d*|sm\d*)(?:[\W_]|$)",
    re.IGNORECASE,
)


def _normalize_list(value):
    if not value:
        return []
    if isinstance(value, str):
        return [value]
    return [str(item) for item in value if item]


def _split_main_and_si(paths):
    """Split a combined list of manuscript/SI paths into (main_paths, si_paths)."""
    if not paths:
        return [], []
    main_list, si_list = [], []
    for p in paths:
        stem = Path(p).stem
        if RE_SI_FILENAME.search(stem):
            si_list.append(p)
        else:
            main_list.append(p)
    return main_list, si_list


def _extract_diff_text(diff_file, git_ref, target_paths):
    """Load unified diff from diff_file or `git diff <git_ref>`, failing loud on warnings."""
    warnings = []
    if diff_file:
        p = Path(diff_file)
        if not p.is_absolute():
            p = Path.cwd() / p
        if p.exists():
            raw = p.read_text(encoding="utf-8", errors="replace")
            if len(raw) > MAX_DIFF_CHARS:
                warnings.append(
                    f"Diff truncated from {len(raw)} to {MAX_DIFF_CHARS} chars; trailing hunks not shown in inline diff."
                )
                return raw[:MAX_DIFF_CHARS] + "\n... [diff truncated at 24,000 chars]", warnings
            return raw, warnings
        msg = f"diff_file not found: {diff_file}"
        warnings.append(msg)
        return f"[{msg}]", warnings
    if git_ref:
        cmd = ["git", "diff", "--unified=3", git_ref]
        if target_paths:
            cmd.append("--")
            cmd.extend(target_paths)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=False)
            if proc.returncode != 0:
                warnings.append(f"git diff {git_ref} exited {proc.returncode}: {(proc.stderr or '').strip()[:200]}")
                return "", warnings
            raw = proc.stdout or ""
            if raw.strip():
                if len(raw) > MAX_DIFF_CHARS:
                    warnings.append(
                        f"Diff truncated from {len(raw)} to {MAX_DIFF_CHARS} chars; trailing hunks not shown in inline diff."
                    )
                    return raw[:MAX_DIFF_CHARS] + "\n... [git diff truncated at 24,000 chars]", warnings
                return raw, warnings
            warnings.append(f"git diff {git_ref} returned empty diff.")
        except Exception as exc:
            warnings.append(f"git diff {git_ref} failed: {exc}")
    return "", warnings


def _compute_raw_gate(active_passes, results, mode: str, diff_warnings=None) -> dict:
    """Compute fail-closed raw subagent gate separating Blocking vs. Advisory issues."""
    failed_passes = []
    verdicts = []
    total_hp = 0
    total_blocking = 0
    unresolved_prior = 0
    total_advisory = 0
    total_findings = 0

    results_list = list(results) if results is not None else []
    for p_cfg, res in zip(active_passes, results_list):
        pid = p_cfg["id"] if isinstance(p_cfg, dict) else str(p_cfg)
        if not isinstance(res, dict):
            failed_passes.append(pid)
            continue

        verdict_val = res.get("verdict")
        if verdict_val:
            verdicts.append(verdict_val)

        if mode == "review":
            raw_findings = res.get("findings")
            if not isinstance(raw_findings, list) or not all(isinstance(f, dict) for f in raw_findings):
                failed_passes.append(pid)
                continue
            total_findings += len(raw_findings)
            hp_items = sum(1 for f in raw_findings if f.get("priority") == "highest_priority")
            blocking_items = sum(
                1
                for f in raw_findings
                if f.get("priority") == "highest_priority" or f.get("action_tag") in ("Fix", "Author check")
            )
            advisory_items = len(raw_findings) - blocking_items
            reported_hp = max(0, int(res.get("highest_priority_count") or 0))
            total_hp += max(reported_hp, hp_items)
            total_blocking += max(reported_hp, blocking_items)
            total_advisory += advisory_items
        else:
            raw_regs = res.get("new_regressions")
            raw_priors = res.get("prior_issue_assessments")
            if raw_regs is None and raw_priors is None:
                failed_passes.append(pid)
                continue
            regs = [] if raw_regs is None else raw_regs
            priors = [] if raw_priors is None else raw_priors
            if (
                not isinstance(regs, list)
                or not isinstance(priors, list)
                or not all(isinstance(f, dict) for f in regs)
                or not all(isinstance(a, dict) for a in priors)
            ):
                failed_passes.append(pid)
                continue
            total_findings += len(regs)
            reg_hp = sum(1 for f in regs if f.get("priority") == "highest_priority")
            reg_blocking = sum(
                1
                for f in regs
                if f.get("priority") == "highest_priority" or f.get("action_tag") in ("Fix", "Author check")
            )
            open_priors = sum(
                1
                for a in priors
                if a.get("status") in ("not_addressed", "partially_addressed", "unclear")
            )
            reported_rem_hp = max(0, int(res.get("remaining_highest_priority_count") or 0))
            total_hp += max(reported_rem_hp, reg_hp)
            total_blocking += max(reported_rem_hp, reg_blocking + open_priors)
            total_advisory += len(regs) - reg_blocking
            unresolved_prior += open_priors

    if len(results_list) < len(active_passes):
        for p_cfg in active_passes[len(results_list):]:
            pid = p_cfg["id"] if isinstance(p_cfg, dict) else str(p_cfg)
            if pid not in failed_passes:
                failed_passes.append(pid)
    elif len(results_list) > len(active_passes):
        failed_passes.append("unexpected_extra_result")

    if failed_passes:
        overall_verdict = "AUDIT_INCOMPLETE"
    elif "REVISION_REQUIRED" in verdicts or total_hp > 0 or total_blocking > 0:
        overall_verdict = "REVISION_REQUIRED"
    elif "MINOR_CLARITY_POLISH" in verdicts or total_advisory > 0:
        overall_verdict = "MINOR_CLARITY_POLISH"
    else:
        overall_verdict = "PASS_CLEAN"

    return {
        "overall_verdict": overall_verdict,
        "failed_passes": failed_passes,
        "total_highest_priority_count": total_hp,
        "total_blocking_count": total_blocking,
        "unresolved_prior_count": unresolved_prior,
        "total_advisory_count": total_advisory,
        "total_findings_count": total_findings,
        "ready_before_main_verification": overall_verdict in ("PASS_CLEAN", "MINOR_CLARITY_POLISH"),
        "diff_warnings": list(diff_warnings or []),
    }


# --- Parse Args ---

combined_report = _normalize_list(args.get("report"))
explicit_main = _normalize_list(args.get("main_files"))
explicit_si = _normalize_list(args.get("si_files"))
figure_files = _normalize_list(args.get("figure_files"))
table_files = _normalize_list(args.get("table_files"))
bib_files = _normalize_list(args.get("bib_files"))
report_text = str(args.get("report_text", "") or "").strip()

if explicit_main or explicit_si:
    main_files = explicit_main
    si_files = explicit_si
else:
    main_files, si_files = _split_main_and_si(combined_report)

if not main_files and not si_files and not report_text:
    raise ValueError("Provide 'main_files' (and optional 'si_files'), 'report', or 'report_text'.")

previous_review = str(args.get("previous_review", "") or "").strip()
diff_file = str(args.get("diff_file", "") or "").strip()
git_ref = str(args.get("git_ref", "") or "").strip()
has_recheck_inputs = bool(previous_review or diff_file or git_ref)

raw_mode = str(args.get("mode", "") or "").strip().lower()
if raw_mode in ("", "auto"):
    mode = "recheck" if has_recheck_inputs else "review"
elif raw_mode in ("review", "initial", "audit"):
    mode = "review"
elif raw_mode in ("recheck", "revision", "verify"):
    mode = "recheck"
else:
    raise ValueError(f"Unsupported mode '{raw_mode}'. Use 'review' or 'recheck'.")

if mode == "recheck" and not has_recheck_inputs:
    raise ValueError("Recheck mode requires 'previous_review', 'diff_file', and/or 'git_ref'.")

domain = str(args.get("domain", "") or "quantitative scientific research").strip()
target_venue = str(args.get("target_venue", "") or "").strip()
context = str(args.get("context", "") or "").strip()
agent_type = str(args.get("agent_type", "research") or "research").strip().lower()
model = str(args.get("model", "inherit") or "inherit").strip()
selected_passes = args.get("passes")

# --- Shared Ground Rules & Negative Scope Fence ---

NEGATIVE_SCOPE_FENCE = """NEGATIVE SCOPE FENCE (MANDATORY — DO NOT WASTE BUDGET HERE):
- Explicitly OUT OF SCOPE: bibliography/DOI formatting checks, software lockfiles, archive hashes, script-to-table provenance manifests, orphan-file cleanup, and global cross-log trial-count reconciliation (unless a specific prose sentence or caption is internally misleading on its own).
- FACTUAL-ACCURACY CARVE-OUT: Excluding bibliography/DOI formatting does NOT exclude verifying the factual accuracy of prose claims about what a cited method assumes, conserves, or establishes.
- Do NOT re-derive lengthy proofs line-by-line or audit routine arithmetic unless needed to verify a specific prose claim.
- Spend 100% of your reasoning budget on sentence-level clarity, object-role precision, claim-to-evidence scope, internal logical consistency, and compiled-PDF reading/layout continuity."""

GROUND_RULES = """GROUND RULES (MANDATORY):
1. NEVER INVENT SCIENTIFIC CONTENT. If author confirmation is required (intended procedure, failed-run denominator, illustrative input, or omitted-comparator rationale), tag the item `Author check` and use `[AUTHOR: ...]`.
2. STRICTLY READ-ONLY AUDIT: Never call `edit_file` or `write_file`. Work completely independently; return your complete critique via `finish`.
3. LOCATE EVERYTHING PRECISELY: cite exact `file:line`, compiled PDF page (when PDFs are supplied), equation/figure/table identifier, and a short verbatim anchor quote.
4. PRIORITIZE CLEARLY: Mark meaning-changing scientific/logical/role/scope errors or severe compiled-PDF breaks as `priority="highest_priority"`, and local clarity/decoding improvements as `priority="standard"`.
5. DO NOT STOP AT AN ARBITRARY CAP: Report every genuine, verified defect inside your scope without padding or cosmetic rewrites."""

RECHECK_RULES = """REVISION RE-CHECK RULES (ANTI-GOALPOST-SHIFTING):
- Verify every prior open `highest_priority` and `Fix` / `Author check` item from `previous_review`, plus any genuine NEW clarity/consistency regressions introduced in the revised/diffed lines.
- Count an issue as addressed ONLY when explicitly repaired in the revised text/figures (zero credit for vague disclaimers).
- Do NOT re-audit untouched paragraphs to manufacture cosmetic nitpicks."""

# --- Pass Definitions ---

PASSES = [
    {
        "id": "clarity_main_auditor",
        "role": "Pass A: Main-Manuscript Clarity & Epistemic-Precision Auditor",
        "review_focus": """Your sole target is the **Main Manuscript and Main Figures/Tables**.
Consult SI files (when provided) via **targeted, claim-anchored lookups**—searching/reading ONLY the specific SI sections, equations, or tables cited or summarized by Main claims (do NOT read an entire long SI linearly before auditing Main)—strictly to verify whether Main Text:
- dropped a hypothesis, precondition, or comparator restriction stated in SI,
- contradicted a theorem, lemma, or corollary proved in SI,
- mislabeled an operational exclusion/cap filter defined in SI, or
- omitted a sign-reversing (`<1x` / negative) worst case or weighted-average reversal present in a cited SI table.
Leave SI-internal prose, SI captions, and SI layout to Pass B (`clarity_si_auditor`).

WALK SECTION BY SECTION IN READING ORDER (Abstract -> Intro -> Methods/Theory -> Main Figures & Tables -> Results/Discussion -> Conclusions) APPLYING THESE 4 UNIVERSAL LENSES:

1. OBJECT-ROLE, RESOURCE-IDENTITY & SYMBOL PRECISION (`object_role_resource`):
   - Inspect prose, equation glosses, table headers, captions, and diagram/flowchart boxes (including diagram `.tex` and compiled figures) for wrong object roles: input object vs. derived observable; transformation/operator/circuit vs. measured output; population parameter vs. realized sample statistic; run execution/completion vs. target attainment vs. formal certification.
   - Flag resource-label conflation: sample/query/operation count reductions misnamed as runtime "speedup"; distinct-element counts conflated with repeated-occurrence counts (e.g., claiming a reuse scheme reduces the mathematical set of unique elements when it eliminates redundant evaluation of repeated occurrences).

2. CONDITIONAL-TO-GENERAL & PROPERTY-PROPAGATION PRECISION (`conditional_property_propagation`):
   - Flag passages across Abstract, Intro, Methods, Results, and Conclusions that:
     (a) merge an exact mathematical identity/invariant with a conditional optimization objective or empirical outcome;
     (b) silently promote conservation or bounds on an intermediate component into conservation of a full composite bound, tail bound, or downstream guarantee;
     (c) drop an SI precondition, hypothesis, or comparator scope when summarizing a claim in Main;
     (d) introduce conditional vs. unconditional probability ambiguity in statistical guarantees under caps or early stopping;
     (e) replace an operational cap/exclusion filter or empirical target-attainment result with a broader mathematical label;
     (f) misdescribe the actual optimizer, constraints, or parameterization implemented in SI;
     (g) project a simulator-masked crossover or limited-model threshold onto real hardware/practice without its excluded bottlenecks.

3. SELF-CONTRADICTIONS, ADVERSE-CASE PAIRING & PROTOCOL CONTINUITY (`logic_adverse_protocol`):
   - Self-contradiction check: test every negative, limitation, or impossibility claim in Results/Discussion/Conclusions against theorems, lemmas, and corollaries established elsewhere in Methods or SI.
   - Mandatory adverse-case pairing & endpoint-only trend check: whenever Main quotes a favorable aggregate (median, mean, or typical gain) from a multi-case table, open that table and check for sign-reversing (`<1x` / negative) worst cases or weighted-average reversals—and check whether a quoted range is actually two condition medians rather than a per-case range. Whenever prose summarizes a multi-row table via first-to-last endpoints ("from row 1 to last row, X rises from A to B"), verify intermediate rows are actually monotonic (not a plateau or dip) and that each system-property column is linked to the mechanism or result it governs.
   - Protocol-variant continuity: whenever two variants of a stopping rule, metric, or protocol coexist, verify every Main comparison and table column/footnote identifies which variant applies.

4. CONCEPT-BEFORE-MACHINERY & READING/LAYOUT ECONOMY (`concept_flow_layout`):
   - Abstract/Intro: flag stacked parallel method-label lists lacking causal integration, misattached action-object phrasing, or overbroad either/or summaries of prior work.
   - Methods: flag conceptual object roles buried inside construction mechanics, and nested loop counters/indices introduced before plain-English control flow.
   - Results, Named Figure Series & Compiled Main PDF: flag overloaded multi-comparison paragraphs, single sentences packing 5+ method tags or multi-baseline x multi-condition ratio matrices better presented as a compact table, and any distinct named comparison/ablation series plotted in a main figure that is never interpreted in body prose (not just the caption). Inspect the compiled Main PDF (if provided) for float/clause splits, legend collisions, widows, or diagram label overlaps.""",
        "recheck_focus": (
            "SCOPE BOUNDARY: Audit Main Manuscript and Main Figures/Tables ONLY (consult SI solely via targeted, "
            "claim-anchored lookups to verify revised Main claims; leave SI-internal edits to Pass B).\n"
            "1. Assess every prior open Main-manuscript issue from `previous_review` against the revised Main text/figures.\n"
            "2. Scan revised/diffed Main lines for `new_regressions` across your 4 universal lenses:\n"
            "   - `object_role_resource` (wrong object roles in prose/captions/diagram boxes; resource-label or unique-vs-repeated conflation),\n"
            "   - `conditional_property_propagation` (identity vs. objective, intermediate vs. composite bound, dropped SI preconditions, probability conditioning ambiguity, filter/optimizer/hardware leaps),\n"
            "   - `logic_adverse_protocol` (self-contradictions with own theorems, hidden <1x/weighted table reversals, endpoint-only trends masking non-monotonic middle rows, missing protocol-variant tags),\n"
            "   - `concept_flow_layout` (stacked lists, concept-before-machinery breaks, unmentioned named figure series, tag-burst prose better suited to a table, Main PDF layout glitches)."
        ),
    },
    {
        "id": "clarity_si_auditor",
        "role": "Pass B: Supporting-Information Clarity, Internal Consistency & Layout Auditor",
        "review_focus": """Your SOLE target is the **Supporting Information (SI prose, SI captions, SI tables, SI figures/flowcharts, and compiled SI PDF)** treated as a **first-class scientific document**.
Consult Main Text **ONLY** to verify cross-document notation and terminology continuity.

MODALITY SEPARATION & LONG-SI SCAN DISCIPLINE:
- Use `.tex` / source text for exact wording, equations, notation, table bodies, and verbatim quotes.
- Use compiled `.pdf` and figure files specifically for layout breaks, float splits, table density/cramping, legend accuracy, and diagram/flowchart inspection.
- For long SIs (>20 pages), scan systematically section-by-section—auditing theory, setup, and protocol sections first, then results, tables, and figures—so middle sections are never skipped.

WALK SECTION BY SECTION THROUGH THE SI (S1 -> end, ALL SI Tables, ALL SI Figures, and compiled SI PDF pages) APPLYING THESE 6 UNIVERSAL LENSES:

1. SI-INTERNAL LOGIC, EPISTEMICS & OUTCOME-STATUS TAXONOMY (`si_logic_outcomes`):
   - Flag any SI sentence or caption that misstates a positive suboptimality/duality gap as certifying global optimality, infers parameter invariance from a matched-input comparison, misapplies a standard domain term to a different physical/mathematical property, or conflates distinct outcome statuses (e.g., calling a batch with capped/uncertified runs "complete" instead of separating executed/logged, reached target, and formally certified).
   - Flag SI-internal hardware/practical projections that contradict bottleneck caveats stated in the same SI section.

2. EXCLUDED-COMPARATOR & OMITTED-ROW JUSTIFICATION FACT CHECK (`excluded_comparator_fact`):
   - Locate EVERY SI sentence or table caption explaining why a prior method, baseline, or benchmark class was omitted ("omitted because...", "excluded because...").
   - Verify whether the stated technical, symmetry, or conservation reason actually applies to EVERY named class/method (consulting `.bib` titles/metadata if provided). Flag any lumped or questionable exclusion excuse as `action_tag="Author check"`.

3. CROSS-DOCUMENT (MAIN -> SI) & SI-INTERNAL NOTATION OVERLOADING (`notation_overloading`):
   - Compare Main's symbol definitions against SI sections, tables, and captions. Flag every symbol that silently changes meaning or index domain—especially an entity-indexed symbol silently reused as a ranked order statistic without upfront redefinition—and flag inconsistent symbols for the same quantity across SI sections.

4. CENSORED / FAILED-RUN DENOMINATORS & PROTOCOL-VARIANT LABELS (`censored_denominators_protocol`):
   - Whenever an SI table or figure reports a mean/aggregate metric alongside <100% completion, convergence, or certification, verify whether the caption explicitly defines how non-completers enter the mean (excluded vs. counted at stall/stopping horizon)—flagging ambiguities or non-monotonic early-stall drops as `action_tag="Author check"`.
   - Verify that every SI table using an alternate protocol/stopping variant explicitly names that variant in its own caption (not only in a distant preamble), and verify that column headers accurately reflect operational exclusion masks.

5. SI FIGURES, LEGENDS & FLOWCHART CONTROL FLOW (`si_figures_flowcharts`):
   - Inspect SI figure PDFs and diagram source files for generic/placeholder cross-references (e.g., "SI Table" without a table number), missing target/marker definitions, and flowchart control-flow bugs (outer loops bypassing reset/planning stages, failure/cap exits misrouted into success boxes, or missing max-iteration exits).

6. COMPILED SI PDF LAYOUT & DECODING ECONOMY (`si_pdf_layout_economy`):
   - Inspect compiled SI PDF pages (if provided) for severe readability/layout defects: full-page floats splitting a prose sentence mid-phrase or fracturing a list across sections, severely cramped multi-value slash-packed cells that should be split, captions lacking a reusable protocol/ratio-direction key, or inconsistent system ordering/polarity across neighboring tables.""",
        "recheck_focus": (
            "SCOPE BOUNDARY: Audit Supporting Information (SI prose, captions, tables, figures, and compiled SI PDF) "
            "as a first-class document (consult Main ONLY for notation/terminology continuity; use `.tex` for wording "
            "and `.pdf`/figures for layout and diagrams).\n"
            "1. Assess every prior open SI issue from `previous_review` against the revised SI text/tables/PDF.\n"
            "2. Scan revised/diffed SI lines for `new_regressions` across your 6 universal lenses:\n"
            "   - `si_logic_outcomes` (duality/optimality overclaims, matched-vs-invariance slips, misapplied domain terms, outcome-status conflation, internal hardware contradictions),\n"
            "   - `excluded_comparator_fact` (questionable or lumped technical excuses for omitted comparators/rows),\n"
            "   - `notation_overloading` (Main->SI or SI-internal symbol domain changes / order-statistic overloads),\n"
            "   - `censored_denominators_protocol` (failed-run mean conventions, missing table-caption protocol tags, mislabeled exclusion headers),\n"
            "   - `si_figures_flowcharts` (generic legend placeholders, missing marker definitions, flowchart routing bugs),\n"
            "   - `si_pdf_layout_economy` (SI PDF float-split prose/lists, cramped cells, missing protocol keys)."
        ),
    },
]

# --- Structured JSON Schemas ---

FINDING_SCHEMA = {
    "type": "object",
    "properties": {
        "priority": {"type": "string", "enum": ["highest_priority", "standard"]},
        "action_tag": {"type": "string", "enum": ["Fix", "Clarity", "Author check"]},
        "section_group": {
            "type": "string",
            "enum": [
                "abstract_and_introduction",
                "methods_and_formulation",
                "assumptions_and_criteria",
                "results_and_claims",
                "si_specific_consistency",
                "figures_and_reading_economy",
            ],
        },
        "lens_tag": {"type": "string"},
        "title": {"type": "string"},
        "location": {"type": "string"},
        "verbatim_passage": {"type": "string"},
        "why_revise": {"type": "string"},
        "suggested_repair": {"type": "string"},
    },
    "required": [
        "priority",
        "action_tag",
        "section_group",
        "lens_tag",
        "title",
        "location",
        "verbatim_passage",
        "why_revise",
        "suggested_repair",
    ],
}

PRIOR_ISSUE_SCHEMA = {
    "type": "object",
    "properties": {
        "original_issue": {"type": "string"},
        "status": {"type": "string", "enum": ["addressed", "partially_addressed", "not_addressed", "unclear"]},
        "evidence": {"type": "string"},
        "remaining_action": {"type": "string"},
    },
    "required": ["original_issue", "status", "evidence", "remaining_action"],
}


def build_schema(run_mode: str):
    if run_mode == "review":
        return {
            "type": "object",
            "properties": {
                "pass_id": {"type": "string"},
                "pass_role": {"type": "string"},
                "verdict": {
                    "type": "string",
                    "enum": ["PASS_CLEAN", "MINOR_CLARITY_POLISH", "REVISION_REQUIRED"],
                },
                "what_is_already_clear": {"type": "string"},
                "highest_priority_summary": {"type": "array", "items": {"type": "string"}},
                "highest_priority_count": {"type": "integer", "minimum": 0},
                "findings": {"type": "array", "items": FINDING_SCHEMA},
            },
            "required": [
                "pass_id",
                "pass_role",
                "verdict",
                "what_is_already_clear",
                "highest_priority_summary",
                "highest_priority_count",
                "findings",
            ],
        }
    return {
        "type": "object",
        "properties": {
            "pass_id": {"type": "string"},
            "pass_role": {"type": "string"},
            "verdict": {
                "type": "string",
                "enum": ["PASS_CLEAN", "MINOR_CLARITY_POLISH", "REVISION_REQUIRED"],
            },
            "remaining_highest_priority_count": {"type": "integer", "minimum": 0},
            "prior_issue_assessments": {"type": "array", "items": PRIOR_ISSUE_SCHEMA},
            "new_regressions": {"type": "array", "items": FINDING_SCHEMA},
        },
        "required": [
            "pass_id",
            "pass_role",
            "verdict",
            "remaining_highest_priority_count",
            "prior_issue_assessments",
            "new_regressions",
        ],
    }


# --- Select Active Passes ---

if selected_passes:
    wanted = set(_normalize_list(selected_passes))
    active_passes = [p for p in PASSES if p["id"] in wanted]
else:
    active_passes = []
    if main_files or report_text:
        active_passes.append(PASSES[0])
    if si_files:
        active_passes.append(PASSES[1])

if not active_passes:
    valid_ids = [p["id"] for p in PASSES]
    raise ValueError(f"No matching passes in {selected_passes}. Valid IDs: {valid_ids}")

diff_text, diff_warnings = (
    _extract_diff_text(diff_file, git_ref, main_files + si_files) if mode == "recheck" else ("", [])
)
for w in diff_warnings:
    log(f"DIFF WARNING: {w}")


def build_inputs_block(pass_id: str) -> str:
    lines = [
        f"Research domain: {domain}",
        f"Audit mode: {mode}",
    ]
    if target_venue:
        lines.append(f"Target venue: {target_venue}")
    if context:
        lines.append(f"Additional user instructions / blinding rules: {context}")

    if pass_id == "clarity_main_auditor":
        if main_files:
            lines.append("PRIMARY TARGET — Main manuscript file(s) to audit line-by-line (including compiled PDF if listed):")
            for p in main_files:
                lines.append(f"  - {p}")
        if report_text:
            lines.append("PRIMARY TARGET — Inline manuscript text:\n---\n" + report_text + "\n---")
        if si_files:
            lines.append("REFERENCE ONLY — SI file(s) (consult strictly to verify Main claims, preconditions, theorems, filters & adverse table rows):")
            for p in si_files:
                lines.append(f"  - {p}")
    else:
        if si_files:
            lines.append("PRIMARY TARGET — Supporting Information file(s) to audit as a first-class document (including compiled SI PDF if listed):")
            for p in si_files:
                lines.append(f"  - {p}")
        if main_files:
            lines.append("REFERENCE ONLY — Main manuscript file(s) (consult strictly for Main->SI notation and terminology continuity):")
            for p in main_files:
                lines.append(f"  - {p}")

    if figure_files:
        lines.append("Figure / diagram file(s) available for inspection:")
        for p in figure_files:
            lines.append(f"  - {p}")
    if table_files:
        lines.append("Table body file(s) / directories referenced by manuscript/SI:")
        for p in table_files:
            lines.append(f"  - {p}")
    if bib_files:
        lines.append("Bibliography file(s) (strictly for verifying factual claims about cited methods/baselines—do NOT audit bibliography or DOI formatting):")
        for p in bib_files:
            lines.append(f"  - {p}")

    if mode == "recheck":
        if previous_review:
            lines.append("Previous clarity audit (if path, read it; else treat as text):\n" + previous_review)
        if diff_text:
            lines.append("Unified diff of changes since previous pass:\n```diff\n" + diff_text + "\n```")

    return "\n".join(lines)


def build_prompt(p_cfg: dict) -> str:
    pid = p_cfg["id"]
    focus = p_cfg["review_focus"] if mode == "review" else p_cfg["recheck_focus"]
    extra = ("\n\n" + RECHECK_RULES) if mode == "recheck" else ""
    return (
        f"You are {p_cfg['role']} (pass_id='{pid}').\n"
        f"Task: Perform an independent blind Manuscript & SI Clarity Audit — {mode.upper()} mode.\n\n"
        f"{build_inputs_block(pid)}\n\n"
        f"{NEGATIVE_SCOPE_FENCE}\n\n"
        f"{GROUND_RULES}{extra}\n\n"
        f"YOUR SPECIFIC AUDIT LENSES:\n{focus}\n\n"
        "Instructions:\n"
        "- Read all assigned primary files completely (including compiled PDFs and figure/table files listed above).\n"
        "- Return your complete structured audit via the `finish` tool matching the required JSON schema.\n"
        f"- Set pass_id='{pid}' and pass_role='{p_cfg['role']}'."
    )


# --- Execute Parallel Blind Passes ---

phase(f"Manuscript Clarity Audit ({len(active_passes)} Parallel Blind Pass{'es' if len(active_passes) > 1 else ''})")
log(
    f"Launching {len(active_passes)} isolated pass(es) in {mode} mode "
    f"[main={len(main_files)}, si={len(si_files)}, agent_type={agent_type}, model={model}]: "
    + ", ".join(p["id"] for p in active_passes)
)

pass_schema = build_schema(mode)
results = await parallel(
    active_passes,
    lambda p_cfg: agent(
        prompt=build_prompt(p_cfg),
        schema=pass_schema,
        role=p_cfg["role"],
        type_name=agent_type,
        model=model,
    ),
)

# --- Compute Fail-Closed Raw Subagent Gate ---

raw_gate = _compute_raw_gate(active_passes, results, mode, diff_warnings)

output = {
    "skill": "manuscript-clarity-audit",
    "mode": mode,
    "domain": domain,
    "target_venue": target_venue or None,
    "main_files": main_files,
    "si_files": si_files,
    "passes_run": [p["id"] for p in active_passes],
    "model": model,
    "agent_type": agent_type,
    "raw_subagent_gate": raw_gate,
    "passes": results,
}

log(
    f"Completed {len(results)} clarity pass(es): overall_verdict={raw_gate['overall_verdict']}, "
    f"failed_passes={raw_gate['failed_passes']}, blocking={raw_gate['total_blocking_count']}, "
    f"advisory={raw_gate['total_advisory_count']}, highest_priority={raw_gate['total_highest_priority_count']}."
)
print(json.dumps(output, indent=2))
