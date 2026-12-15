#!/usr/bin/env python3
"""Cross-host pure-Python CLI bridge for Claude Code, OpenAI Codex, and custom harnesses.

Runs the exact prompt builders, JSON schemas, 0-token pre-flight linter, cross-domain
overlay isolation, and fail-closed gates from `screen_idea.py` / `review_panel.py`
without requiring Antigravity's `run_workflow` runtime (zero external dependencies).

Usage:
    # 1. Export per-reviewer prompts + JSON schemas for any stage
    python scripts/export_panel.py export --workflow review --stage stage1 \
        --report reports/manuscript.tex --extra-files src/ --out-dir .audit_prompts

    python scripts/export_panel.py export --workflow screen --track numerical_algorithm \
        --idea "Adaptive importance sampling for ..." --out-dir .screen_prompts

    # 2. Evaluate the fail-closed gate on collected JSON reviewer outputs
    python scripts/export_panel.py gate --stage stage1a --results-dir .audit_results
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

ADVISORY_REVIEWERS = {"average_reader", "student_reviewer"}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (text or "agent").lower()).strip("_")[:48]


def _extract_id(prompt: str, role: str) -> str:
    m = re.search(r"(?:reviewer_id|scout_id)='([^']+)'", prompt or "")
    if m:
        return m.group(1)
    if "Idea Generator" in (role or ""):
        return "idea_generator"
    return _slug(role)


def export_prompts(workflow: str, args_dict: dict, out_dir: Path, cwd: Path | None = None) -> dict:
    """Execute workflow script with a prompt-capturing shim (zero LLM calls)."""
    script_map = {"screen": SCREEN_SCRIPT, "review": REVIEW_SCRIPT, "loop": LOOP_SCRIPT}
    script_path = script_map[workflow]
    if not script_path.is_file():
        raise FileNotFoundError(f"Workflow script not found: {script_path}")

    # Skip Phase 2 Pivot Red-Team during dry export (it depends on Phase 1 candidate Pivots)
    export_args = dict(args_dict)
    if workflow == "loop":
        export_args["max_rounds"] = 1
        export_args["run_day1_pilot"] = False
    else:
        export_args.setdefault("skip_pivot_red_team", True)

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
                captured.append(
                    {
                        "id": aid,
                        "role": role or aid,
                        "agent_type": type_name,
                        "model": model or "inherit",
                        "requires_shell": aid == "code_math_auditor",
                        "requires_web_search": aid in ("supervisor_strategist", "literature_novelty_strategist"),
                        "forbid_web_search": aid == "student_reviewer",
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
            if workflow in ("screen", "loop"):
                stub.update({"scout_id": aid, "scout_role": role or aid})
                if aid == "literature_novelty_strategist":
                    stub.update({"live_search_status": "searched_live", "novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR", "pivot_options": []})
            else:
                stub.update({"reviewer_id": aid, "reviewer_role": role or aid})
                if aid == "code_math_auditor":
                    stub.update({"stage0_verdict": "ALIGNED_FAIL_LOUD", "p0_p1_count": 0, "stage0_closed": True, "execution_status": "no_runnable_targets"})
                elif aid == "baseline_killer":
                    stub.update({"baseline_verdict": "SOLID_BASELINE", "p0_count": 0, "p0_p1_count": 0, "stage1a_closed": True})
                elif aid == "theory_mechanism_critic":
                    stub.update({"theory_verdict": "SOUND_WITHIN_SCOPE", "p0_count": 0, "p0_p1_count": 0})
                elif aid == "savings_origin_auditor":
                    stub.update({
                        "savings_origin_ledger": [],
                        "overall_ledger_verdict": "CLEAN_CONSERVED",
                        "p0_count": 0,
                        "p0_p1_count": 0,
                    })
                elif aid == "supervisor_strategist":
                    stub.update({"live_search_status": "searched_live", "novelty_assessment": {"novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR"}, "candidate_pivots": []})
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
        manifest_agents.append(
            {
                "index": idx,
                "id": item["id"],
                "role": item["role"],
                "recommended_model": item["model"],
                "requires_read_only_shell": item["requires_shell"],
                "requires_web_search": item["requires_web_search"],
                "forbid_web_search": item.get("forbid_web_search", False),
                "prompt_file": prompt_file.name,
                "schema_file": schema_file.name,
            }
        )

    manifest = {
        "workflow": workflow,
        "args": export_args,
        "logs": logs,
        "agent_count": len(manifest_agents),
        "agents": manifest_agents,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def evaluate_gate(stage: str, reviews: list[dict], mode: str = "review") -> dict:
    """Deterministic fail-closed Stage 0 / 1 / 2 / 3 gate evaluator for non-Antigravity hosts."""
    items_key = "findings" if mode == "review" else "remaining_or_new_findings"
    blocking = []
    total_p0_p1 = 0

    by_id = {r.get("reviewer_id", ""): r for r in reviews}
    baseline_rev = by_id.get("baseline_killer")
    theory_rev = by_id.get("theory_mechanism_critic")
    ledger_rev = by_id.get("savings_origin_auditor")
    stage1a_composite = None

    for rev in reviews:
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
            else sum(1 for it in rev.get(items_key, []) if it.get("priority") == "essential")
        )
        total_p0_p1 += p01

        if rid == "code_math_auditor":
            v = rev.get("stage0_verdict", "SILENT_POLLUTION_RISK")
            ex = rev.get("execution_status", "no_runnable_targets")
            if not (p01 == 0 and v == "ALIGNED_FAIL_LOUD" and ex in ("executed_passed", "no_runnable_targets")):
                blocking.append(f"stage0_open (verdict={v}, p0_p1={p01}, exec={ex})")
        elif rid == "supervisor_strategist":
            nov = (rev.get("novelty_assessment") or {}).get("novelty_verdict")
            if nov == "OVERLAP_OR_INCREMENTAL_RISK":
                blocking.append("novelty_verdict=OVERLAP_OR_INCREMENTAL_RISK")
            if rev.get("live_search_status") == "blocked_or_offline":
                blocking.append("supervisor_strategist_live_search=blocked_or_offline")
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
            else (sum(1 for it in baseline_rev.get(items_key, []) if it.get("priority") == "essential") if baseline_rev else 0)
        )
        baseline_p0 = (
            baseline_rev["p0_count"] if (baseline_rev and isinstance(baseline_rev.get("p0_count"), int))
            else (0 if baseline_v in ("SOLID_BASELINE", "MECHANISM_SOLID_PARITY_FIX_NEEDED") else baseline_p01)
        ) if baseline_rev else 0
        if baseline_v == "MECHANISM_SOLID_PARITY_FIX_NEEDED" and baseline_p0 > 0:
            baseline_v = "HANDICAPPED_BASELINE_RERUN_REQUIRED"

        theory_p01 = (
            theory_rev["p0_p1_count"] if (theory_rev and isinstance(theory_rev.get("p0_p1_count"), int))
            else (sum(1 for it in theory_rev.get(items_key, []) if it.get("priority") == "essential") if theory_rev else 0)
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
            else (sum(1 for it in ledger_rev.get(items_key, []) if it.get("priority") == "essential") if ledger_rev else 0)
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
            (ledger_rev is not None and (ledger_v == "COLLAPSED_OR_NET_NEGATIVE" or ledger_p0 > 0))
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
            "can_advance_to_stage1b": comp_v in ("CLEAN_PASS", "PASS_WITH_SCOPE_TRIM"),
        }
        if comp_v != "CLEAN_PASS":
            blocking.append(f"stage1a_open (composite_verdict={comp_v}, savings_origin={ledger_v}, baseline={baseline_v}, theory={theory_v}, p0_p1={comp_p01})")

    if total_p0_p1 > 0:
        blocking.insert(0, f"total_p0_p1_count={total_p0_p1}")

    return {
        "stage": stage,
        "mode": mode,
        "reviewers_evaluated": [r.get("reviewer_id", "unknown") for r in reviews],
        "total_p0_p1_count": total_p0_p1,
        "stage1a_composite_gate": stage1a_composite,
        "blocking_reasons": blocking,
        "ready_to_advance": len(blocking) == 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Cross-host prompt exporter & fail-closed gate evaluator")
    sub = parser.add_subparsers(dest="command", required=True)

    p_exp = sub.add_parser("export", help="Export exact per-agent prompts and JSON schemas")
    p_exp.add_argument("--workflow", choices=("review", "screen", "loop"), required=True)
    p_exp.add_argument("--out-dir", required=True, help="Output directory for prompts, schemas, and manifest.json")
    p_exp.add_argument("--stage", default="stage0", help="Stage for --workflow review (stage0, stage1a, stage1b, stage1, stage2, stage3)")
    p_exp.add_argument("--mode", default="review", choices=("review", "recheck"))
    p_exp.add_argument("--report", nargs="*", default=[], help="Manuscript / spec file path(s)")
    p_exp.add_argument("--extra-files", nargs="*", default=[], help="Code, configs, tests, .bib, or SI file(s)")
    p_exp.add_argument("--track", default="auto", help="Track for --workflow screen/loop (numerical_algorithm, pure_theory, engineering_portfolio, auto)")
    p_exp.add_argument("--idea", default="", help="Idea pitch text for --workflow screen")
    p_exp.add_argument("--idea-files", nargs="*", default=[], help="Idea note file(s) for --workflow screen")
    p_exp.add_argument("--problem-space", default="", help="Target problem space for --workflow loop")
    p_exp.add_argument("--graveyard-json", default="", help="Optional JSON file with {graveyard: [...], design_space_constraints: [...]} for --workflow loop")
    p_exp.add_argument("--cutoff-year", type=int, default=None, help="Optional temporal cutoff year for screen/review/loop")
    p_exp.add_argument("--domain", default="", help="Explicit research domain (auto-suppresses mismatched local overlay)")
    p_exp.add_argument("--target-venue", default="", help="Target venue or agency")
    p_exp.add_argument("--args-json", default="", help="Optional JSON file with full workflow Args overrides")

    p_gate = sub.add_parser("gate", help="Evaluate fail-closed stage gate over collected reviewer JSON files")
    p_gate.add_argument("--stage", required=True)
    p_gate.add_argument("--mode", default="review", choices=("review", "recheck"))
    p_gate.add_argument("--results-dir", required=True, help="Directory of reviewer output *.json files")

    args = parser.parse_args()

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
        if args.cutoff_year is not None:
            payload["cutoff_year"] = args.cutoff_year
        if args.domain:
            payload["domain"] = args.domain
        if args.target_venue:
            payload["target_venue"] = args.target_venue

        manifest = export_prompts(args.workflow, payload, Path(args.out_dir))
        print(json.dumps(manifest, indent=2))
        return 0

    results_dir = Path(args.results_dir)
    reviews = [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(results_dir.glob("*.json"))
        if p.name != "manifest.json"
    ]
    gate = evaluate_gate(args.stage, reviews, mode=args.mode)
    print(json.dumps(gate, indent=2))
    return 0 if gate["ready_to_advance"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
