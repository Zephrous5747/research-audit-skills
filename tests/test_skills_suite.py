"""Fast (<5 s, zero-LLM) regression tests for the Research Audit Skill Suite."""

import ast
import asyncio
import importlib.util
import io
import json
from contextlib import redirect_stdout
from pathlib import Path

import pytest

SUITE_ROOT = Path(__file__).resolve().parents[1]
SCREEN_SCRIPT = SUITE_ROOT / "idea-novelty-screen" / "scripts" / "screen_idea.py"
REVIEW_SCRIPT = SUITE_ROOT / "scientific-report-review" / "scripts" / "review_panel.py"
LOOP_SCRIPT = SUITE_ROOT / "idea-falsification-loop" / "scripts" / "run_idea_loop.py"
CLARITY_SCRIPT = SUITE_ROOT / "manuscript-clarity-audit" / "scripts" / "clarity_audit.py"
LINTER_SCRIPT = SUITE_ROOT / "scientific-report-review" / "scripts" / "preflight_lint.py"


def _load_linter():
    spec = importlib.util.spec_from_file_location("preflight_lint", str(LINTER_SCRIPT))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_workflow_script(script_path: Path, args_dict: dict, fake_agent_fn, monkeypatch, cwd=None):
    """Execute a top-level-await workflow script locally with mocked workflow primitives."""
    src = script_path.read_text(encoding="utf-8")
    # Wrap top-level await script into an async function for deterministic unit testing
    indented = "\n".join("    " + line for line in src.splitlines())
    wrapped = "async def _workflow_main():\n" + indented + "\n"
    code_obj = compile(wrapped, str(script_path), "exec")

    logs = []

    def _log(*parts):
        logs.append(" ".join(str(p) for p in parts))

    def _phase(name):
        logs.append(f"[PHASE] {name}")

    def _agent(prompt=None, schema=None, role=None, type_name="self", workspace="inherit", model=None):
        if schema is None:
            history = [prompt or ""]

            async def _session(turn_prompt, turn_schema=None):
                history.append(turn_prompt or "")
                return fake_agent_fn(
                    prompt="\n\n".join(history),
                    schema=turn_schema,
                    role=role,
                    type_name=type_name,
                    model=model,
                )

            return _session

        async def _coro():
            return fake_agent_fn(prompt=prompt, schema=schema, role=role, type_name=type_name, model=model)

        return _coro()

    async def _parallel(items, fn):
        return await asyncio.gather(*(fn(item) for item in items))

    ns = {
        "__file__": str(script_path),
        "args": args_dict,
        "log": _log,
        "phase": _phase,
        "agent": _agent,
        "parallel": _parallel,
    }
    if cwd is not None:
        monkeypatch.chdir(cwd)
    exec(code_obj, ns)
    buf = io.StringIO()
    with redirect_stdout(buf):
        asyncio.run(ns["_workflow_main"]())
    return json.loads(buf.getvalue()), logs


# --- 1. Syntax & Schema Integrity ---


@pytest.mark.parametrize("script_path", [SCREEN_SCRIPT, REVIEW_SCRIPT])
def test_async_compile_and_pivot_red_team_schema(script_path):
    src = script_path.read_text(encoding="utf-8")
    compile(src, str(script_path), "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
    tree = ast.parse(src)
    assigns = [
        n
        for n in tree.body
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "PIVOT_RED_TEAM_SCHEMA" for t in n.targets)
    ]
    assert len(assigns) == 1
    schema = ast.literal_eval(assigns[0].value)
    assert set(schema["required"]) >= {"live_search_status", "summary", "pivot_audit", "design_space_constraints"}
    assert schema["properties"]["live_search_status"]["enum"] == [
        "searched_live",
        "used_supplied_brief",
        "skipped_all_dropped",
        "blocked_or_offline",
    ]
    verdict_enum = schema["properties"]["pivot_audit"]["items"]["properties"]["pivot_verdict"]["enum"]
    assert verdict_enum == ["SURVIVES_RED_TEAM", "VIABLE_WITH_PATCH", "NEEDS_FRESH_SCREEN", "DROP_PIVOT"]


# --- 2. screen_idea.py Fail-Closed Gates & Phase 2 Search Propagation ---


def test_screen_idea_blocks_proceed_when_search_offline(tmp_path, monkeypatch):
    def fake_agent(prompt, schema, role, type_name, model):
        if "Pivot Red-Team" in (role or ""):
            assert type_name == "self"
            return {
                "live_search_status": "blocked_or_offline",
                "summary": "Offline in test",
                "pivot_audit": [
                    {
                        "pivot_title": "P1",
                        "strongest_cheap_baseline": "B",
                        "primary_math_or_scaling_trap": "T",
                        "pivot_verdict": "DROP_PIVOT",
                        "one_line_patch": "N/A",
                    }
                ],
                "design_space_constraints": ["Must beat B."],
            }
        if "scout_id='literature_novelty_strategist'" in prompt:
            return {
                "scout_id": "literature_novelty_strategist",
                "scout_role": role,
                "summary": "s",
                "fatal_blocker_count": 0,
                "key_risks": [],
                "live_search_status": "blocked_or_offline",
                "novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR",
                "irreducible_novelty_wedge": "w",
                "prior_art_hits": [],
                "referee2_premortem": "Two sentences.",
                "pivot_options": [{"pivot_title": "P1", "core_twist": "t", "why_stronger": "w", "theorem_or_experiment_hook": "h"}],
            }
        sid = "baseline_feasibility_killer" if "baseline_feasibility_killer" in prompt else "theory_limits_critic"
        out = {
            "scout_id": sid,
            "scout_role": role,
            "summary": "ok",
            "fatal_blocker_count": 0,
            "key_risks": [],
        }
        if sid == "baseline_feasibility_killer":
            out.update({"strongest_cheap_baseline": "b", "day1_pilots": []})
        else:
            out.update({"scaling_and_bounds_summary": "s", "predicted_failure_modes": []})
        return out

    data, _ = _run_workflow_script(
        SCREEN_SCRIPT,
        {"track": "numerical_algorithm", "idea": "Fast Monte Carlo estimator with low variance"},
        fake_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    gate = data["screen_gate"]
    assert gate["recommendation"] == "NEEDS_LIVE_SEARCH_VERIFICATION"
    assert gate["search_verification_required"] is True
    assert gate["phase2_live_search_status"] == "blocked_or_offline"
    assert gate["pivot_red_team_counts"]["dropped"] == 1
    assert gate["pivot_red_team_counts"]["needs_fresh_screen"] == 0


def test_screen_idea_phase2_offline_triggers_search_flag(tmp_path, monkeypatch):
    def fake_agent(prompt, schema, role, type_name, model):
        if "Pivot Red-Team" in (role or ""):
            return {
                "live_search_status": "blocked_or_offline",
                "summary": "offline",
                "pivot_audit": [],
                "design_space_constraints": [],
            }
        if "scout_id='literature_novelty_strategist'" in prompt:
            return {
                "scout_id": "literature_novelty_strategist",
                "scout_role": role,
                "summary": "s",
                "fatal_blocker_count": 0,
                "key_risks": [],
                "live_search_status": "searched_live",
                "novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR",
                "irreducible_novelty_wedge": "w",
                "prior_art_hits": [],
                "referee2_premortem": "Two sentences.",
                "pivot_options": [{"pivot_title": "P1", "core_twist": "t", "why_stronger": "w", "theorem_or_experiment_hook": "h"}],
            }
        sid = "baseline_feasibility_killer" if "baseline_feasibility_killer" in prompt else "theory_limits_critic"
        out = {"scout_id": sid, "scout_role": role, "summary": "ok", "fatal_blocker_count": 0, "key_risks": []}
        if sid == "baseline_feasibility_killer":
            out.update({"strongest_cheap_baseline": "b", "day1_pilots": []})
        else:
            out.update({"scaling_and_bounds_summary": "s", "predicted_failure_modes": []})
        return out

    data, _ = _run_workflow_script(
        SCREEN_SCRIPT,
        {"track": "engineering_portfolio", "idea": "Build a benchmark pipeline"},
        fake_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    assert data["screen_gate"]["recommendation"] == "PROCEED_TO_PROTOTYPE"
    assert data["screen_gate"]["search_verification_required"] is True


# --- 3. review_panel.py Fail-Closed Gates, Required Schemas & Stage 2 Rules ---


def test_review_panel_stage0_blocked_by_permission_fails_closed(tmp_path, monkeypatch):
    def fake_agent(prompt, schema, role, type_name, model):
        assert type_name == "self"
        return {
            "reviewer_id": "code_math_auditor",
            "reviewer_role": role,
            "summary": "Static clean, shell blocked.",
            "findings": [],
            "stage0_verdict": "ALIGNED_FAIL_LOUD",
            "p0_p1_count": 0,
            "stage0_closed": True,
            "execution_status": "blocked_by_permission",
        }

    data, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {"stage": "stage0", "report_text": "Spec text"},
        fake_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    assert data["stage0_gate"]["stage0_closed"] is False
    assert "STATIC_ALIGNED_RUN_SMOKE_IN_MAIN" in data["stage0_gate"]["next_action"]
    assert data["stage_gate"]["ready_to_advance"] is False


def test_review_panel_stage1_combined_gate_and_r9_required_fields(tmp_path, monkeypatch):
    seen_schemas = {}

    def fake_agent(prompt, schema, role, type_name, model):
        if "Pivot Red-Team" in (role or ""):
            assert type_name == "self"
            return {
                "live_search_status": "skipped_all_dropped",
                "summary": "All dropped on math.",
                "pivot_audit": [
                    {
                        "pivot_title": "P1",
                        "strongest_cheap_baseline": "B",
                        "primary_math_or_scaling_trap": "T",
                        "pivot_verdict": "DROP_PIVOT",
                        "one_line_patch": "N/A",
                    }
                ],
                "design_space_constraints": ["Must beat B."],
            }
        if "reviewer_id='baseline_killer'" in prompt:
            return {
                "reviewer_id": "baseline_killer",
                "reviewer_role": role,
                "summary": "Solid",
                "findings": [],
                "baseline_verdict": "SOLID_BASELINE",
                "p0_count": 0,
                "p0_p1_count": 0,
                "stage1a_closed": True,
            }
        if "reviewer_id='theory_mechanism_critic'" in prompt:
            return {
                "reviewer_id": "theory_mechanism_critic",
                "reviewer_role": role,
                "summary": "Ok",
                "findings": [],
                "theory_verdict": "SOUND_WITHIN_SCOPE",
                "p0_count": 0,
                "p0_p1_count": 0,
            }
        if "reviewer_id='savings_origin_auditor'" in prompt:
            return {
                "reviewer_id": "savings_origin_auditor",
                "reviewer_role": role,
                "summary": "Conserved",
                "findings": [],
                "savings_origin_ledger": [],
                "overall_ledger_verdict": "CLEAN_CONSERVED",
                "p0_count": 0,
                "p0_p1_count": 0,
            }
        seen_schemas["r9"] = schema
        return {
            "reviewer_id": "novelty_strategist",
            "reviewer_role": role,
            "summary": "Overlap found",
            "findings": [],
            "live_search_status": "searched_live",
            "novelty_assessment": {
                "novelty_verdict": "OVERLAP_OR_INCREMENTAL_RISK",
                "target_venue_bar_analysis": "Below bar",
                "irreducible_new_idea": "None",
                "contributions": [],
            },
            "candidate_pivots": [{"pivot_title": "P1", "core_twist": "t", "theorem_or_experiment_hook": "h"}],
        }

    data, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {"stage": "stage1", "report_text": "Draft text"},
        fake_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    assert set(seen_schemas["r9"]["required"]) >= {"live_search_status", "novelty_assessment"}
    assert data["stage1a_gate"]["closed"] is True
    assert data["stage_gate"]["ready_to_advance"] is False
    assert "novelty_verdict=OVERLAP_OR_INCREMENTAL_RISK" in data["stage_gate"]["blocking_reasons"]


def test_review_panel_stage2_prompts_schemas_and_recheck_diff_warning(tmp_path, monkeypatch):
    seen = {}

    def fake_agent(prompt, schema, role, type_name, model):
        for rid in (
            "structure_narrative",
            "reproducibility_code",
            "claims_definitions",
            "prose_style",
            "figures_refs_format",
            "conciseness_editor",
        ):
            if f"reviewer_id='{rid}'" in prompt:
                seen[rid] = (prompt, schema)
                res = {
                    "reviewer_id": rid,
                    "reviewer_role": role,
                    "domain_verdict": "ready_to_share",
                    "p0_p1_count": 0,
                    "summary": "ok",
                    "prior_issue_assessments": [],
                    "remaining_or_new_findings": [],
                }
                if rid == "reproducibility_code":
                    res["reproducibility_rating"] = "insufficient"
                if rid == "claims_definitions":
                    res["conclusion_support_assessments"] = []
                if rid == "conciseness_editor":
                    res["compression_ledger"] = []
                return res
        raise AssertionError(f"Unexpected role {role}")

    data, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {
            "stage": "stage2",
            "mode": "recheck",
            "previous_review": "prior",
            "diff_file": "missing_diff.patch",
            "report_text": "Revised text",
        },
        fake_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    # structure_narrative prompt has specimen_openings carve-out; conciseness_editor no longer checks Abstract >2 baselines
    assert "specimen_openings" in seen["structure_narrative"][0]
    assert "Flag >2 distinct baselines" not in seen["conciseness_editor"][0]
    # Required role deliverables enforced
    assert "reproducibility_rating" in seen["reproducibility_code"][1]["required"]
    assert "conclusion_support_assessments" in seen["claims_definitions"][1]["required"]
    assert "compression_ledger" in seen["conciseness_editor"][1]["required"]
    # Fail-closed on insufficient reproducibility & fail-loud on missing diff_file
    assert data["stage_gate"]["ready_to_advance"] is False
    assert "reproducibility_rating=insufficient" in data["stage_gate"]["blocking_reasons"]
    assert any("diff_file not found" in w for w in data["stage_gate"]["diff_warnings"])


def test_review_panel_stage2_review_prompts_and_overlay_injection(tmp_path, monkeypatch):
    overlay_dir = tmp_path / ".agents" / "skills"
    overlay_dir.mkdir(parents=True)
    (overlay_dir / "local_overlay.md").write_text("Custom lab style prior: use vector EPS.\n", encoding="utf-8")
    extra_code = tmp_path / "secret_code.py"
    extra_code.write_text("try:\n    x = 1\nexcept:\n    pass\n", encoding="utf-8")

    seen = {}
    seen_models = {}
    seen_schemas = {}

    def fake_agent(prompt, schema, role, type_name, model):
        for rid in (
            "structure_narrative",
            "reproducibility_code",
            "claims_definitions",
            "prose_style",
            "figures_refs_format",
            "conciseness_editor",
            "average_reader",
        ):
            if f"reviewer_id='{rid}'" in prompt:
                seen[rid] = prompt
                seen_models[rid] = model
                seen_schemas[rid] = schema
                res = {"reviewer_id": rid, "reviewer_role": role, "summary": "ok", "findings": []}
                if rid == "reproducibility_code":
                    res["reproducibility_rating"] = "sufficient"
                if rid == "conciseness_editor":
                    res["compression_ledger"] = []
                if rid == "average_reader":
                    res["plain_english_reconstruction"] = {
                        "problem": "p",
                        "prior_work_vs_new_delta_from_abstract": "delta",
                        "method_steps": "m",
                        "headline_result_and_baseline": "h",
                        "main_limitation": "l",
                    }
                    res["walkout_point"] = {
                        "location": "Sec 2.2",
                        "trigger": "10-line algebra wall",
                        "why_reader_stops_linear_reading": "No plain-English summary before derivation",
                    }
                    res["friction_hotspots"] = [
                        {
                            "location": "Sec 2.2",
                            "friction_type": "math_wall_no_intuition",
                            "quote_or_cue": "Eqs. (4)-(9)",
                            "why_it_breaks_flow": "Reader loses the story when skipping equations",
                            "suggested_story_fix": "Add 1-sentence intuition before Eq. (4) and move steps to SI",
                        }
                    ]
                    res["where_i_got_lost_or_bored"] = [
                        {"location": "Sec 2", "confusion_or_guess": "g", "what_is_missing": "x"}
                    ]
                    # Advisory reviewer must NOT auto-block stage_gate even if it tags an item essential
                    res["findings"] = [
                        {
                            "priority": "essential",
                            "category": "clarity",
                            "location": "Sec 2",
                            "issue": "Lost here",
                            "why_it_matters": "Bored",
                            "author_question_or_placeholder": "Clarify",
                        }
                    ]
                return res
        raise AssertionError(f"Unexpected role {role}")

    data, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {
            "stage": "stage2",
            "mode": "review",
            "report_text": "Draft text",
            "extra_files": [str(extra_code)],
        },
        fake_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    # Slim Stage 2 default runs the 3 computational-paper audit pillars (prose_style/figures_refs_format decoupled as opt-in)
    assert set(seen.keys()) == {
        "structure_narrative",
        "reproducibility_code",
        "claims_definitions",
        "conciseness_editor",
        "average_reader",
    }
    assert "specimen_openings" in seen["structure_narrative"]
    assert "SHORT-ROUTE PARITY" in seen["structure_narrative"]
    assert "single canonical definition in SI" in seen["claims_definitions"]
    assert "three-way epistemic separation" in seen["claims_definitions"]
    assert "verify_citations.py" in seen["reproducibility_code"]
    assert "Flag >2 distinct baselines" not in seen["conciseness_editor"]
    assert "Custom lab style prior: use vector EPS." in seen["structure_narrative"]
    assert "Custom lab style prior: use vector EPS." in seen["reproducibility_code"]
    assert "Custom lab style prior: use vector EPS." in seen["conciseness_editor"]
    # average_reader checks: flash default, Main+SI only (zero overlay/extra_files/lint), advisory non-blocking
    assert seen_models["average_reader"] == "flash"
    assert seen_models["structure_narrative"] == "inherit"
    assert set(seen_schemas["average_reader"]["required"]) >= {
        "plain_english_reconstruction",
        "walkout_point",
        "friction_hotspots",
        "where_i_got_lost_or_bored",
    }
    assert (
        "prior_work_vs_new_delta_from_abstract"
        in seen_schemas["average_reader"]["properties"]["plain_english_reconstruction"]["required"]
    )
    assert "Custom lab style prior" not in seen["average_reader"]
    assert "secret_code.py" not in seen["average_reader"]
    assert "PRE-LINTER" not in seen["average_reader"]
    assert data["reviewer_models"]["average_reader"] == "flash"
    assert data["reader_two_pass_active"] is False
    assert data["stage_gate"]["total_p0_p1_count"] == 0
    assert data["stage_gate"]["ready_to_advance"] is True


def test_review_panel_r11_two_pass_and_r1_storyflow_linter(tmp_path, monkeypatch):
    main_tex = tmp_path / "manuscript.tex"
    si_tex = tmp_path / "supplement.tex"
    long_stretch = " ".join(f"word{i}" for i in range(470))
    main_tex.write_text(
        "\\begin{document}\n"
        "\\section{Methods}\n"
        "We start with a dense derivation.\n"
        "\\begin{align}\n"
        "a_1 &= b_1 \\\\\n"
        "a_2 &= b_2 \\\\\n"
        "a_3 &= b_3 \\\\\n"
        "a_4 &= b_4 \\\\\n"
        "a_5 &= b_5 \\\\\n"
        "a_6 &= b_6\n"
        "\\end{align}\n"
        "Next step.\n"
        "\\begin{equation}\nx = 1\n\\end{equation}\n"
        "Then.\n"
        "\\begin{equation}\ny = 2\n\\end{equation}\n"
        "Hence.\n"
        "\\begin{equation}\nz = 3\n\\end{equation}\n\n"
        "Here $A_{ij}^k$ maps $B_{mn}^p$, $C_{rs}^q$, $D_{uv}^w$, $\\alpha$, $\\beta$, $\\gamma$, $\\delta$, $\\epsilon$, $\\zeta$ into $\\eta$.\n\n"
        f"{long_stretch}.\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    si_tex.write_text("\\begin{document}\n\\section{SI Details}\nFull proof here.\n\\end{document}\n", encoding="utf-8")

    calls = []
    r1_prompts = []

    def fake_agent(prompt, schema, role, type_name, model):
        calls.append((role, prompt, schema, model))
        if "PASS 1/2" in prompt:
            return {
                "main_only_summary": "Main has a math wall in Methods.",
                "plain_english_reconstruction": {
                    "problem": "p",
                    "prior_work_vs_new_delta_from_abstract": "d",
                    "method_steps": "m",
                    "headline_result_and_baseline": "h",
                    "main_limitation": "l",
                },
                "walkout_point": {
                    "location": "Methods",
                    "trigger": "6-line align wall",
                    "why_reader_stops_linear_reading": "No intuition",
                },
                "unresolved_main_gaps_and_si_jumps": [
                    {
                        "location": "Methods",
                        "missing_or_deferred_item": "Undefined alpha_k jump to SI",
                        "breaks_main_story": True,
                    }
                ],
                "friction_hotspots": [
                    {
                        "location": "Methods",
                        "friction_type": "math_wall_no_intuition",
                        "quote_or_cue": "align block",
                        "why_it_breaks_flow": "Opaque algebra",
                        "suggested_story_fix": "Move to SI",
                    }
                ],
            }
        if "reviewer_id='average_reader'" in prompt:
            out = {
                "reviewer_id": "average_reader",
                "reviewer_role": role,
                "summary": "ok",
                "findings": [],
                "plain_english_reconstruction": {
                    "problem": "p",
                    "prior_work_vs_new_delta_from_abstract": "d",
                    "method_steps": "m",
                    "headline_result_and_baseline": "h",
                    "main_limitation": "l",
                },
                "walkout_point": {
                    "location": "Methods",
                    "trigger": "6-line align wall",
                    "why_reader_stops_linear_reading": "No intuition",
                },
                "friction_hotspots": [
                    {
                        "location": "Methods",
                        "friction_type": "math_wall_no_intuition",
                        "quote_or_cue": "align block",
                        "why_it_breaks_flow": "Opaque algebra",
                        "suggested_story_fix": "Move to SI",
                    }
                ],
                "where_i_got_lost_or_bored": [],
            }
            if "PASS 2/2" in prompt:
                out["two_pass_si_audit"] = {
                    "pass1_gaps_resolved_by_si": ["alpha_k defined in SI"],
                    "pass1_gaps_still_missing": [],
                    "essential_story_buried_in_si": ["Core intuition lives only in SI"],
                    "main_si_flipping_verdict": "Requires flipping to SI mid-Methods.",
                }
            return out
        for rid in ("structure_narrative", "reproducibility_code", "claims_definitions", "prose_style", "figures_refs_format"):
            if f"reviewer_id='{rid}'" in prompt:
                if rid == "structure_narrative":
                    r1_prompts.append(prompt)
                res = {"reviewer_id": rid, "reviewer_role": role, "summary": "ok", "findings": []}
                if rid == "reproducibility_code":
                    res["reproducibility_rating"] = "sufficient"
                return res
        raise AssertionError(f"Unexpected role {role}")

    # Pass SI first to verify smart Main-vs-SI filename splitting
    data, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {"stage": "stage2a", "mode": "review", "report": [str(si_tex), str(main_tex)]},
        fake_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    assert data["reader_two_pass_active"] is True

    # structure_narrative receives all 3 0-token storyflow cognitive-load buckets
    assert len(r1_prompts) == 1
    assert "Math-wall bursts" in r1_prompts[0]
    assert "Symbol-density / working-memory spikes" in r1_prompts[0]
    assert "Long unanchored prose stretches" in r1_prompts[0]

    # average_reader ran Pass 1 (Main-only, ZERO SI path or pre-linter) and Pass 2 (Main+SI + frozen Pass 1 notes)
    reader_calls = [c for c in calls if "Blind Average Reader" in c[0]]
    assert len(reader_calls) == 2
    p1_role, p1_prompt, p1_schema, p1_model = reader_calls[0]
    p2_role, p2_prompt, p2_schema, p2_model = reader_calls[1]
    assert "Pass 1/2" in p1_role and p1_model == "flash"
    assert "manuscript.tex" in p1_prompt and "supplement.tex" not in p1_prompt
    assert "PRE-LINTER" not in p1_prompt
    assert set(p1_schema["required"]) >= {"walkout_point", "friction_hotspots", "unresolved_main_gaps_and_si_jumps"}
    assert "Pass 2/2" in p2_role and p2_model == "flash"
    assert "manuscript.tex" in p2_prompt and "supplement.tex" in p2_prompt
    assert "Undefined alpha_k jump to SI" in p2_prompt
    assert "PRE-LINTER" not in p2_prompt
    assert "two_pass_si_audit" in p2_schema["required"]

    reader_out = next(r for r in data["reviews"] if r["reviewer_id"] == "average_reader")
    assert "pass1_main_only" in reader_out and "two_pass_si_audit" in reader_out

    # Explicit reader_two_pass=False forces single-pass average_reader even with >=2 files
    calls.clear()
    data_1p, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {"stage": "stage2a", "mode": "review", "report": [str(main_tex), str(si_tex)], "reader_two_pass": False},
        fake_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    assert data_1p["reader_two_pass_active"] is False
    reader_calls_1p = [c for c in calls if "Blind Average Reader" in c[0]]
    assert len(reader_calls_1p) == 1
    assert "two_pass_si_audit" not in reader_calls_1p[0][2]["required"]


# --- 4. preflight_lint.py Regression Tests (All 6 Fixed Bugs) ---


def test_preflight_lint_wb_md_emdash_bib_inline_table_and_nested_caption(tmp_path):
    linter = _load_linter()

    # 1. Binary open(..., "wb") detected
    py_file = tmp_path / "writer.py"
    py_file.write_text('with open("out.bin", "wb") as f:\n    f.write(b"x")\n', encoding="utf-8")

    # 2. Markdown frontmatter, HR, table separator, and fenced code do NOT trigger em_dashes
    md_file = tmp_path / "doc.md"
    md_file.write_text(
        "---\n"
        "title: Demo\n"
        "---\n\n"
        "---\n\n"
        "| A | B |\n"
        "| --- | --- |\n"
        "| 1 | 2 |\n\n"
        "```text\n"
        "ignored --- inside code\n"
        "```\n\n"
        "Real prose --- should trigger.\n",
        encoding="utf-8",
    )

    # 3. .bib checks actual field assignments, not substrings in title
    bib_file = tmp_path / "refs.bib"
    bib_file.write_text(
        "@article{bad2026,\n"
        "  author = {Doe, J.},\n"
        "  title = {A 20-year study of journalism and volume pages},\n"
        "}\n",
        encoding="utf-8",
    )

    # 4. Inline tabular + nested-brace \caption{}
    repeated = "Shared boilerplate caption text for \\textbf{method} evaluation across systems"
    tex_file = tmp_path / "paper.tex"
    tex_file.write_text(
        "\\begin{document}\n"
        + "\n".join(f"\\caption{{{repeated} run {i}.}}" for i in range(4))
        + "\n\\begin{tabular}{ccc}\n"
        "A & -- & 1 \\\\\n"
        "B & -- & 1 \\\\\n"
        "C & -- & 1 \\\\\n"
        "D & -- & 1 \\\\\n"
        "E & -- & 1 \\\\\n"
        "F & -- & 1 \\\\\n"
        "\\end{tabular}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )

    rep = linter.run_preflight_lint([str(py_file), str(md_file), str(bib_file), str(tex_file)], base_dir=str(tmp_path))

    # Assertions
    assert rep["code"].get("potential_non_atomic_writes"), "open(..., 'wb') must be flagged"
    em_hits = rep["tex_md"].get("em_dashes", [])
    assert len(em_hits) == 1 and "Real prose" in em_hits[0], f"Unexpected em_dash hits: {em_hits}"
    bib_hits = rep["bib"].get("bib_incomplete_entries", [])
    assert len(bib_hits) == 1 and "year" in bib_hits[0] and "journal" in bib_hits[0], bib_hits
    assert rep["compression"].get("repeated_caption_phrases"), "Nested-brace captions must be parsed"
    assert any("inline tabular" in h for h in rep["compression"].get("table_bloat_and_sparsity", [])), rep["compression"]

    # 5. Plot-script hygiene: clean 1-column PDF defaults (lw=1.5, fontsize=10) pass; extreme values (<1.0 / <8) trigger advisory hits
    clean_plot = tmp_path / "plot_clean.py"
    clean_plot.write_text(
        "import matplotlib.pyplot as plt\n"
        "plt.plot([0, 1], [0, 1], linewidth=1.5)\n"
        "plt.xlabel('x', fontsize=10)\n"
        "plt.savefig('fig.pdf')\n",
        encoding="utf-8",
    )
    tiny_plot = tmp_path / "plot_tiny.py"
    tiny_plot.write_text(
        "import matplotlib.pyplot as plt\n"
        "plt.plot([0, 1], [0, 1], lw=0.5)\n"
        "plt.xlabel('x', fontsize=6)\n"
        "plt.title('Repeat caption')\n"
        "plt.savefig('fig.pdf')\n",
        encoding="utf-8",
    )
    rep_clean = linter.run_preflight_lint([str(clean_plot)], base_dir=str(tmp_path))
    assert not rep_clean["code"].get("plot_script_hygiene"), f"Clean 1-column script should pass: {rep_clean['code']}"
    rep_tiny = linter.run_preflight_lint([str(tiny_plot)], base_dir=str(tmp_path))
    tiny_hits = rep_tiny["code"].get("plot_script_hygiene", [])
    assert len(tiny_hits) == 3 and all("advisory:" in h for h in tiny_hits), tiny_hits


# --- 5. Cross-Platform Agent Skills Compliance (Antigravity / Claude Code / Codex) ---


def test_agent_skills_standard_compliance_and_links():
    import re
    import yaml

    skill_mds = sorted(SUITE_ROOT.glob("*/SKILL.md"))
    assert len(skill_mds) == 7
    md_link_re = re.compile(r"\[[^\]]+\]\((\.\.?/[^)#]+)")

    for smd in skill_mds:
        raw = smd.read_text(encoding="utf-8")
        assert raw.startswith("---"), f"{smd} missing YAML frontmatter"
        parts = raw.split("---", 2)
        assert len(parts) == 3, f"{smd} malformed YAML frontmatter"
        meta = yaml.safe_load(parts[1])
        name = meta.get("name", "")
        desc = meta.get("description", "")
        folder = smd.parent.name
        assert name == folder, f"{smd}: name '{name}' != folder '{folder}'"
        assert re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) and len(name) <= 64
        assert 1 <= len(desc) <= 1024, f"{smd}: description len {len(desc)} > 1024"

        # Every relative markdown link inside SKILL.md must resolve to an existing file
        for rel_target in md_link_re.findall(parts[2]):
            resolved = (smd.parent / rel_target).resolve()
            assert resolved.exists(), f"{smd}: broken relative link '{rel_target}'"

    # All workflow scripts must include .claude/skills and .codex/skills in _skill_root_candidates
    for script_path in (SCREEN_SCRIPT, REVIEW_SCRIPT, LOOP_SCRIPT):
        src = script_path.read_text(encoding="utf-8")
        assert '".claude"' in src and '".codex"' in src, f"{script_path} missing cross-platform skill roots"


# --- 6. Cross-Domain Local Overlay Isolation & Stage 0/1A Evaluator Sanity Probes ---


def _write_lab_overlay(tmp_path: Path):
    overlay_dir = tmp_path / ".agents" / "skills"
    overlay_dir.mkdir(parents=True, exist_ok=True)
    (overlay_dir / "local_config.yaml").write_text(
        'default_domain: "computational chemistry / quantum physics"\n'
        'default_venues:\n  - "PRX Quantum"\n'
        'arxiv_categories:\n  - "quant-ph"\n',
        encoding="utf-8",
    )
    (overlay_dir / "local_overlay.md").write_text(
        "Quantum lab sentinel: VQE HF CCSD Trillium.\n",
        encoding="utf-8",
    )


def test_review_panel_cross_domain_overlay_auto_suppression_and_overrides(tmp_path, monkeypatch):
    _write_lab_overlay(tmp_path)

    def make_fake(captured: dict):
        def fake_agent(prompt, schema, role, type_name, model):
            for rid in ("baseline_killer", "theory_mechanism_critic", "savings_origin_auditor", "novelty_strategist"):
                if f"reviewer_id='{rid}'" in prompt:
                    captured[rid] = prompt
                    if rid == "baseline_killer":
                        return {
                            "reviewer_id": rid,
                            "reviewer_role": role,
                            "summary": "ok",
                            "findings": [],
                            "baseline_verdict": "SOLID_BASELINE",
                            "p0_count": 0,
                            "p0_p1_count": 0,
                            "stage1a_closed": True,
                        }
                    if rid == "theory_mechanism_critic":
                        return {
                            "reviewer_id": rid,
                            "reviewer_role": role,
                            "summary": "ok",
                            "findings": [],
                            "theory_verdict": "SOUND_WITHIN_SCOPE",
                            "p0_count": 0,
                            "p0_p1_count": 0,
                        }
                    if rid == "savings_origin_auditor":
                        return {
                            "reviewer_id": rid,
                            "reviewer_role": role,
                            "summary": "ok",
                            "findings": [],
                            "savings_origin_ledger": [],
                            "overall_ledger_verdict": "CLEAN_CONSERVED",
                            "p0_count": 0,
                            "p0_p1_count": 0,
                        }
                    if rid == "novelty_strategist":
                        return {
                            "reviewer_id": rid,
                            "reviewer_role": role,
                            "summary": "ok",
                            "findings": [],
                            "live_search_status": "searched_live",
                            "novelty_assessment": {
                                "novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR",
                                "target_venue_bar_analysis": "ok",
                                "irreducible_new_idea": "ok",
                                "contributions": [],
                            },
                            "candidate_pivots": [],
                        }
            raise AssertionError(f"Unexpected role {role}")

        return fake_agent

    # (A) Cross-domain override auto-suppresses local_overlay.md, venues, and arXiv categories
    cap_cross = {}
    data_cross, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {
            "stage": "stage1",
            "domain": "astrophysics / exoplanet radial-velocity",
            "report_text": "RV benchmark draft",
            "skip_pivot_red_team": True,
        },
        make_fake(cap_cross),
        monkeypatch,
        cwd=tmp_path,
    )
    assert data_cross["local_overlay_loaded"]["applied"] is False
    assert data_cross["local_overlay_loaded"]["skipped_reason"] == "cross_domain_override"
    for rid, prompt in cap_cross.items():
        assert "Quantum lab sentinel" not in prompt, f"{rid} leaked local_overlay.md cross-domain"
        assert "PRX Quantum" not in prompt, f"{rid} leaked default_venues cross-domain"
        assert "quant-ph" not in prompt, f"{rid} leaked arxiv_categories cross-domain"

    # (B) In-domain run keeps local_overlay.md, venues, and arXiv categories
    cap_in = {}
    data_in, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {"stage": "stage1", "domain": "quantum chemistry", "report_text": "VQE draft", "skip_pivot_red_team": True},
        make_fake(cap_in),
        monkeypatch,
        cwd=tmp_path,
    )
    assert data_in["local_overlay_loaded"]["applied"] is True
    assert data_in["local_overlay_loaded"]["skipped_reason"] is None
    assert "Quantum lab sentinel" in cap_in["theory_mechanism_critic"]
    assert "Quantum lab sentinel" in cap_in["savings_origin_auditor"]
    assert "Quantum lab sentinel" in cap_in["novelty_strategist"]
    assert "PRX Quantum" in cap_in["novelty_strategist"]
    assert "quant-ph" in cap_in["novelty_strategist"]

    # (C) Explicit skip_local_overlay=True suppresses even in-domain
    cap_skip = {}
    data_skip, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {
            "stage": "stage1b",
            "domain": "quantum chemistry",
            "skip_local_overlay": True,
            "report_text": "VQE draft",
            "skip_pivot_red_team": True,
        },
        make_fake(cap_skip),
        monkeypatch,
        cwd=tmp_path,
    )
    assert data_skip["local_overlay_loaded"]["applied"] is False
    assert data_skip["local_overlay_loaded"]["skipped_reason"] == "explicit_skip"
    assert "Quantum lab sentinel" not in cap_skip["novelty_strategist"]
    assert "quant-ph" not in cap_skip["novelty_strategist"]

    # (D) Explicit skip_local_overlay=False forces overlay even cross-domain
    cap_force = {}
    data_force, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {
            "stage": "stage1b",
            "domain": "astrophysics",
            "skip_local_overlay": False,
            "report_text": "RV draft",
            "skip_pivot_red_team": True,
        },
        make_fake(cap_force),
        monkeypatch,
        cwd=tmp_path,
    )
    assert data_force["local_overlay_loaded"]["applied"] is True
    assert "Quantum lab sentinel" in cap_force["novelty_strategist"]


def test_screen_idea_cross_domain_overlay_auto_suppression(tmp_path, monkeypatch):
    _write_lab_overlay(tmp_path)

    def make_fake(captured: dict):
        def fake_agent(prompt, schema, role, type_name, model):
            if "scout_id='literature_novelty_strategist'" in prompt:
                captured["lit"] = prompt
                return {
                    "scout_id": "literature_novelty_strategist",
                    "scout_role": role,
                    "summary": "s",
                    "fatal_blocker_count": 0,
                    "key_risks": [],
                    "live_search_status": "searched_live",
                    "novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR",
                    "irreducible_novelty_wedge": "w",
                    "prior_art_hits": [],
                    "referee2_premortem": "Two sentences.",
                    "pivot_options": [],
                }
            sid = "baseline_feasibility_killer" if "baseline_feasibility_killer" in prompt else "theory_limits_critic"
            captured[sid] = prompt
            out = {"scout_id": sid, "scout_role": role, "summary": "ok", "fatal_blocker_count": 0, "key_risks": []}
            if sid == "baseline_feasibility_killer":
                out.update({"strongest_cheap_baseline": "b", "day1_pilots": []})
            else:
                out.update({"scaling_and_bounds_summary": "s", "predicted_failure_modes": []})
            return out

        return fake_agent

    cap_cross = {}
    data_cross, _ = _run_workflow_script(
        SCREEN_SCRIPT,
        {
            "track": "numerical_algorithm",
            "domain": "astrophysics / exoplanet radial-velocity",
            "idea": "RV model fitting benchmark",
            "skip_pivot_red_team": True,
        },
        make_fake(cap_cross),
        monkeypatch,
        cwd=tmp_path,
    )
    assert data_cross["local_overlay_loaded"]["applied"] is False
    assert data_cross["local_overlay_loaded"]["skipped_reason"] == "cross_domain_override"
    for sid, prompt in cap_cross.items():
        assert "Quantum lab sentinel" not in prompt, f"{sid} leaked local_overlay.md cross-domain"
        assert "PRX Quantum" not in prompt
        assert "quant-ph" not in prompt

    cap_in = {}
    data_in, _ = _run_workflow_script(
        SCREEN_SCRIPT,
        {
            "track": "numerical_algorithm",
            "domain": "quantum physics",
            "idea": "VQE variance reduction",
            "skip_pivot_red_team": True,
        },
        make_fake(cap_in),
        monkeypatch,
        cwd=tmp_path,
    )
    assert data_in["local_overlay_loaded"]["applied"] is True
    assert "Quantum lab sentinel" in cap_in["lit"]
    assert "PRX Quantum" in cap_in["lit"]
    assert "quant-ph" in cap_in["lit"]


def test_stage0_and_stage1a_evaluator_sanity_and_parity_clauses_loaded(tmp_path, monkeypatch):
    seen = {}

    def fake_stage0(prompt, schema, role, type_name, model):
        seen["r0"] = prompt
        return {
            "reviewer_id": "code_math_auditor",
            "reviewer_role": role,
            "summary": "ok",
            "findings": [],
            "stage0_verdict": "ALIGNED_FAIL_LOUD",
            "p0_p1_count": 0,
            "stage0_closed": True,
            "execution_status": "no_runnable_targets",
        }

    def fake_stage1a(prompt, schema, role, type_name, model):
        if "reviewer_id='baseline_killer'" in prompt:
            seen["r7"] = prompt
            return {
                "reviewer_id": "baseline_killer",
                "reviewer_role": role,
                "summary": "ok",
                "findings": [],
                "baseline_verdict": "SOLID_BASELINE",
                "p0_count": 0,
                "p0_p1_count": 0,
                "stage1a_closed": True,
            }
        if "reviewer_id='theory_mechanism_critic'" in prompt:
            seen["r8"] = prompt
            return {
                "reviewer_id": "theory_mechanism_critic",
                "reviewer_role": role,
                "summary": "ok",
                "findings": [],
                "theory_verdict": "SOUND_WITHIN_SCOPE",
                "p0_count": 0,
                "p0_p1_count": 0,
            }
        seen["r13"] = prompt
        return {
            "reviewer_id": "savings_origin_auditor",
            "reviewer_role": role,
            "summary": "ok",
            "findings": [],
            "savings_origin_ledger": [],
            "overall_ledger_verdict": "CLEAN_CONSERVED",
            "p0_count": 0,
            "p0_p1_count": 0,
        }

    def fake_stage1b(prompt, schema, role, type_name, model):
        return {
            "reviewer_id": "novelty_strategist",
            "reviewer_role": role,
            "summary": "ok",
            "findings": [],
            "live_search_status": "searched_live",
            "novelty_assessment": {
                "novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR",
                "target_venue_bar_analysis": "ok",
                "irreducible_new_idea": "ok",
                "contributions": [],
            },
            "candidate_pivots": [],
        }

    _run_workflow_script(REVIEW_SCRIPT, {"stage": "stage0", "report_text": "Benchmark spec"}, fake_stage0, monkeypatch, cwd=tmp_path)
    _run_workflow_script(REVIEW_SCRIPT, {"stage": "stage1a", "report_text": "Benchmark spec"}, fake_stage1a, monkeypatch, cwd=tmp_path)
    _run_workflow_script(REVIEW_SCRIPT, {"stage": "stage1b", "report_text": "Benchmark spec"}, fake_stage1b, monkeypatch, cwd=tmp_path)

    for phrase in ("Ground-Truth / Oracle Solvability", "Null/Empty-Model", "Monotonicity / Garbage-Padding", "Zero-Leakage & Denominator"):
        assert phrase in seen["r0"], f"code_math_auditor prompt missing Stage 0 probe: {phrase}"
    for phrase in ("Interaction & input parity", "Objective–proxy alignment", "DO NOT REPORT"):
        assert phrase in seen["r7"], f"baseline_killer prompt missing Stage 1A check: {phrase}"
    for stripped in ("unshared beats shared", "magnitude-sorted ordering"):
        assert stripped not in seen["r7"], f"baseline_killer prompt still contains stripped domain-specific hint: {stripped}"
    assert "MATHEMATICAL PROOF SOUNDNESS" in seen["r8"], "theory_mechanism_critic prompt missing Stage 1A mathematical proof focus"
    assert "DO NOT REPORT" in seen["r8"], "theory_mechanism_critic prompt missing exclusion fence"
    assert "Clairvoyant / Oracle Budget Leaks" in seen["r13"], "savings_origin_auditor prompt missing Flash-proof Bucket 3 scan"


# --- 7. Offline Prior-Art Brief Guard & Retrospective cutoff_year ---


def test_review_panel_offline_search_status_guard_and_cutoff_year(tmp_path, monkeypatch):
    seen = {}

    def fake_agent(prompt, schema, role, type_name, model):
        assert type_name == "research"
        if "Pivot Red-Team" in (role or ""):
            seen["prt"] = prompt
            # Simulate a rogue offline agent falsely reporting 'searched_live'
            return {
                "live_search_status": "searched_live",
                "summary": "audited offline",
                "pivot_audit": [
                    {
                        "pivot_title": "P1",
                        "strongest_cheap_baseline": "B",
                        "primary_math_or_scaling_trap": "T",
                        "pivot_verdict": "VIABLE_WITH_PATCH",
                        "one_line_patch": "Trim scope.",
                    }
                ],
                "design_space_constraints": [],
            }
        if "reviewer_id='novelty_strategist'" in prompt:
            seen["r9"] = prompt
            return {
                "reviewer_id": "novelty_strategist",
                "reviewer_role": role,
                "summary": "ok",
                "findings": [],
                "live_search_status": "searched_live",
                "novelty_assessment": {
                    "novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR",
                    "target_venue_bar_analysis": "ok",
                    "irreducible_new_idea": "ok",
                    "contributions": [],
                },
                "candidate_pivots": [{"pivot_title": "P1", "core_twist": "t", "theorem_or_experiment_hook": "h"}],
            }
        return {"reviewer_id": "theory_mechanism_critic", "reviewer_role": role, "summary": "ok", "findings": []}

    # (A) Offline + prior_art_summary + cutoff_year=2025 -> rogue 'searched_live' normalized to 'used_supplied_brief'
    data_with_brief, logs_a = _run_workflow_script(
        REVIEW_SCRIPT,
        {
            "stage": "stage1b",
            "agent_type": "research",
            "cutoff_year": 2025,
            "prior_art_summary": "Verified pre-2026 dossier sentinel",
            "report_text": "Draft text",
        },
        fake_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    assert data_with_brief["cutoff_year"] == 2025
    assert data_with_brief["search_window"] == "2022-2025"
    assert "2025-12-31" in seen["r9"]
    assert "2025-12-31" in seen["prt"]
    assert "Verified pre-2026 dossier sentinel" in seen["prt"]
    assert "NEVER report `searched_live`" in seen["prt"]
    r9 = next(r for r in data_with_brief["reviews"] if r["reviewer_id"] == "novelty_strategist")
    assert r9["live_search_status"] == "used_supplied_brief"
    assert data_with_brief["pivot_red_team"]["live_search_status"] == "used_supplied_brief"
    assert data_with_brief["stage_gate"]["search_verification_required"] is False
    assert any("SEARCH_STATUS_GUARD" in line for line in logs_a)

    # (B) Offline WITHOUT prior_art_summary -> rogue 'searched_live' fails closed to 'blocked_or_offline'
    data_no_brief, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {
            "stage": "stage1b",
            "agent_type": "research",
            "cutoff_year": 2025,
            "report_text": "Draft text",
        },
        fake_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    r9_nb = next(r for r in data_no_brief["reviews"] if r["reviewer_id"] == "novelty_strategist")
    assert r9_nb["live_search_status"] == "blocked_or_offline"
    assert data_no_brief["pivot_red_team"]["live_search_status"] == "blocked_or_offline"
    assert data_no_brief["stage_gate"]["search_verification_required"] is True
    assert data_no_brief["stage_gate"]["ready_to_advance"] is False


def test_screen_idea_offline_search_status_guard_and_cutoff_year(tmp_path, monkeypatch):
    seen = {}

    def fake_agent(prompt, schema, role, type_name, model):
        assert type_name == "research"
        if "Pivot Red-Team" in (role or ""):
            seen["prt"] = prompt
            return {
                "live_search_status": "searched_live",
                "summary": "audited offline",
                "pivot_audit": [
                    {
                        "pivot_title": "P1",
                        "strongest_cheap_baseline": "B",
                        "primary_math_or_scaling_trap": "T",
                        "pivot_verdict": "SURVIVES_RED_TEAM",
                        "one_line_patch": "N/A",
                    }
                ],
                "design_space_constraints": [],
            }
        if "scout_id='literature_novelty_strategist'" in prompt:
            seen["lit"] = prompt
            return {
                "scout_id": "literature_novelty_strategist",
                "scout_role": role,
                "summary": "s",
                "fatal_blocker_count": 0,
                "key_risks": [],
                "live_search_status": "searched_live",
                "novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR",
                "irreducible_novelty_wedge": "w",
                "prior_art_hits": [],
                "referee2_premortem": "Two sentences.",
                "pivot_options": [{"pivot_title": "P1", "core_twist": "t", "why_stronger": "w", "theorem_or_experiment_hook": "h"}],
            }
        sid = "baseline_feasibility_killer" if "baseline_feasibility_killer" in prompt else "theory_limits_critic"
        out = {"scout_id": sid, "scout_role": role, "summary": "ok", "fatal_blocker_count": 0, "key_risks": []}
        if sid == "baseline_feasibility_killer":
            out.update({"strongest_cheap_baseline": "b", "day1_pilots": []})
        else:
            out.update({"scaling_and_bounds_summary": "s", "predicted_failure_modes": []})
        return out

    data, _ = _run_workflow_script(
        SCREEN_SCRIPT,
        {
            "track": "numerical_algorithm",
            "agent_type": "research",
            "cutoff_year": 2025,
            "prior_art_summary": "Pre-2026 idea dossier sentinel",
            "idea": "New QPE spectral amplification scheme",
        },
        fake_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    assert data["cutoff_year"] == 2025
    assert data["search_window"] == "2019-2025"
    assert "2025-12-31" in seen["lit"]
    assert "2025-12-31" in seen["prt"]
    assert "Pre-2026 idea dossier sentinel" in seen["prt"]
    assert data["screen_gate"]["live_search_status"] == "used_supplied_brief"
    assert data["screen_gate"]["phase2_live_search_status"] == "used_supplied_brief"
    assert data["screen_gate"]["search_verification_required"] is False
    assert data["screen_gate"]["recommendation"] == "PROCEED_TO_PROTOTYPE"


# --- 8. Stage 1A 4-Tier baseline_killer Calibration & Fail-Closed P0 Escalation ---


def test_review_panel_stage1a_four_tier_verdict_and_p0_escalation(tmp_path, monkeypatch):
    seen_prompt = {}

    # (A) MECHANISM_SOLID_PARITY_FIX_NEEDED with p0_count=0 -> can_advance_to_stage1b=True, closed=False
    def fake_parity_only(prompt, schema, role, type_name, model):
        seen_prompt["r7"] = prompt
        assert "MECHANISM_SOLID_PARITY_FIX_NEEDED" in schema["properties"]["baseline_verdict"]["enum"]
        assert "p0_count" in schema["properties"]
        return {
            "reviewer_id": "baseline_killer",
            "reviewer_role": role,
            "summary": "Core Discovery survives; localized table/scope P1s only.",
            "findings": [
                {
                    "priority": "essential",
                    "category": "P1_parity",
                    "location": "Table 4",
                    "issue": "Printed norm convention mismatch",
                    "why_it_matters": "Clarity",
                    "author_question_or_placeholder": "[AUTHOR: fix column]",
                }
            ],
            "baseline_verdict": "MECHANISM_SOLID_PARITY_FIX_NEEDED",
            "p0_count": 0,
            "p0_p1_count": 1,
            "stage1a_closed": False,
        }

    data_a, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {"stage": "stage1a", "reviewers": ["baseline_killer"], "report_text": "Strong Discovery paper with table typo"},
        fake_parity_only,
        monkeypatch,
        cwd=tmp_path,
    )
    assert "Severity, Materiality & Scope Calibration" in seen_prompt["r7"]
    assert "DO NOT REPORT" in seen_prompt["r7"]
    g_a = data_a["stage1a_gate"]
    assert g_a["baseline_verdict"] == "MECHANISM_SOLID_PARITY_FIX_NEEDED"
    assert g_a["composite_verdict"] == "PASS_WITH_SCOPE_TRIM"
    assert g_a["p0_count"] == 0 and g_a["p0_p1_count"] == 1
    assert g_a["closed"] is False
    assert g_a["can_advance_to_stage1b"] is True
    assert "PASS_WITH_SCOPE_TRIM" in g_a["next_action"]

    # (B) Fail-closed escalation: MECHANISM_SOLID_PARITY_FIX_NEEDED with p0_count>0 escalates to HANDICAPPED_BASELINE_RERUN_REQUIRED
    def fake_inconsistent_p0(prompt, schema, role, type_name, model):
        return {
            "reviewer_id": "baseline_killer",
            "reviewer_role": role,
            "summary": "Has a P0 leak",
            "findings": [],
            "baseline_verdict": "MECHANISM_SOLID_PARITY_FIX_NEEDED",
            "p0_count": 2,
            "p0_p1_count": 2,
            "stage1a_closed": False,
        }

    data_b, logs_b = _run_workflow_script(
        REVIEW_SCRIPT,
        {"stage": "stage1a", "reviewers": ["baseline_killer"], "report_text": "Leaky benchmark"},
        fake_inconsistent_p0,
        monkeypatch,
        cwd=tmp_path,
    )
    g_b = data_b["stage1a_gate"]
    assert g_b["baseline_verdict"] == "HANDICAPPED_BASELINE_RERUN_REQUIRED"
    assert g_b["composite_verdict"] == "HARD_BLOCK_COLLAPSED"
    assert g_b["can_advance_to_stage1b"] is False
    assert any("STAGE1A_VERDICT_GUARD" in line for line in logs_b)


# --- 7. Citation Verifier (arXiv / Crossref / Semantic Scholar) & Cross-Host Export Bridge ---


def test_verify_citations_offline_and_mocked_apis(tmp_path):
    verifier_path = SUITE_ROOT / "scientific-report-review" / "scripts" / "verify_citations.py"
    spec = importlib.util.spec_from_file_location("verify_citations", str(verifier_path))
    vc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vc)

    bib = tmp_path / "refs.bib"
    bib.write_text(
        "@article{good_arxiv,\n"
        "  author = {Smith, A.},\n"
        "  title = {Adaptive Variance Reduction for Sparse Linear Solvers},\n"
        "  year = {2025},\n"
        "  eprint = {2501.01234},\n"
        "  archivePrefix = {arXiv},\n"
        "}\n"
        "@article{bad_year_doi,\n"
        "  author = {Lee, B.},\n"
        "  title = {Fast Matrix Preconditioning},\n"
        "  year = {2019},\n"
        "  doi = {10.1000/test.doi},\n"
        "}\n"
        "@article{ghost_paper,\n"
        "  author = {Fake, C.},\n"
        "  title = {Nonexistent Quantum Magic Paper},\n"
        "  year = {2026},\n"
        "}\n"
        "@article{good_arxiv,\n"
        "  title = {Duplicate key entry},\n"
        "}\n",
        encoding="utf-8",
    )
    tex = tmp_path / "paper.tex"
    tex.write_text(r"\cite{good_arxiv,missing_key_99}", encoding="utf-8")

    # Offline structural + undefined-cite audit
    off = vc.verify_citations([str(bib), str(tex)], offline=True)
    assert off["duplicate_bib_keys"] == ["good_arxiv"]
    assert off["undefined_cite_keys"] == ["missing_key_99"]
    assert off["counts"].get("MISSING_FIELDS", 0) >= 1

    # Mocked live APIs (arXiv Atom XML + Crossref DOI + Crossref title miss)
    def fake_fetcher(url: str, timeout: float = 8.0) -> bytes:
        if "export.arxiv.org" in url:
            return (
                b'<?xml version="1.0" encoding="UTF-8"?>'
                b'<feed xmlns="http://www.w3.org/2005/Atom">'
                b"<entry>"
                b"<id>http://arxiv.org/abs/2501.01234v1</id>"
                b"<published>2025-01-05T00:00:00Z</published>"
                b"<title>Adaptive Variance Reduction for Sparse Linear Solvers</title>"
                b"</entry></feed>"
            )
        if "api.crossref.org/works/10.1000" in url:
            return json.dumps(
                {
                    "message": {
                        "DOI": "10.1000/test.doi",
                        "title": ["Fast Matrix Preconditioning"],
                        "issued": {"date-parts": [[2024]]},
                    }
                }
            ).encode("utf-8")
        if "api.crossref.org/works?" in url:
            return json.dumps({"message": {"items": []}}).encode("utf-8")
        raise AssertionError(f"Unexpected URL {url}")

    live = vc.verify_citations([str(bib), str(tex)], offline=False, delay=0.0, fetcher=fake_fetcher)
    by_key = {}
    for r in live["results"]:
        by_key.setdefault(r["key"], []).append(r["status"])
    assert "VERIFIED" in by_key["good_arxiv"]
    assert by_key["bad_year_doi"] == ["TITLE_OR_YEAR_MISMATCH"]
    assert by_key["ghost_paper"] == ["NOT_FOUND_SUSPECT"]


def test_export_panel_cross_host_cli_and_gate(tmp_path):
    exporter_path = SUITE_ROOT / "scripts" / "export_panel.py"
    if not exporter_path.is_file():
        pytest.skip("export_panel.py lives in the packaged repo root")

    spec = importlib.util.spec_from_file_location("export_panel", str(exporter_path))
    ep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ep)

    draft = tmp_path / "draft.tex"
    draft.write_text("\\begin{document}\\section{Intro}Test.\\end{document}\n", encoding="utf-8")
    out_dir = tmp_path / "exported_stage1"
    manifest = ep.export_prompts(
        "review",
        {"stage": "stage1", "report": [str(draft)], "domain": "numerical linear algebra"},
        out_dir,
        cwd=tmp_path,
    )
    assert manifest["agent_count"] == 4
    ids = [a["id"] for a in manifest["agents"]]
    assert ids == ["baseline_killer", "theory_mechanism_critic", "savings_origin_auditor", "novelty_strategist"]
    for a in manifest["agents"]:
        assert (out_dir / a["prompt_file"]).is_file()
        assert (out_dir / a["schema_file"]).is_file()

    # Fail-closed gate check on collected results
    gate_fail = ep.evaluate_gate(
        "stage1a",
        [{"reviewer_id": "baseline_killer", "baseline_verdict": "HANDICAPPED_BASELINE_RERUN_REQUIRED", "p0_p1_count": 1}],
    )
    assert gate_fail["ready_to_advance"] is False
    gate_pass = ep.evaluate_gate(
        "stage1a",
        [{"reviewer_id": "baseline_killer", "baseline_verdict": "SOLID_BASELINE", "p0_p1_count": 0}],
    )
    assert gate_pass["ready_to_advance"] is True

    # Loop workflow export carries graveyard + constraints cleanly for Claude Code / Codex
    loop_out = tmp_path / "exported_loop"
    loop_manifest = ep.export_prompts(
        "loop",
        {
            "problem_space": "Fast sparse preconditioning",
            "domain": "numerical linear algebra",
            "track": "numerical_algorithm",
            "initial_graveyard": [{"round": 1, "idea_title": "DeadIdea", "killed_at": "idea_novelty_screen", "failure_mode": "Beaten by ILU(0)"}],
            "initial_constraints": ["Must beat ILU(0) on total matvec cost"],
        },
        loop_out,
        cwd=tmp_path,
    )
    assert loop_manifest["agent_count"] == 1
    assert loop_manifest["agents"][0]["id"] == "idea_generator"
    gen_prompt = (loop_out / loop_manifest["agents"][0]["prompt_file"]).read_text(encoding="utf-8")
    assert "DeadIdea" in gen_prompt and "Must beat ILU(0) on total matvec cost" in gen_prompt


# --- 8. Idea Falsification Loop (`idea-falsification-loop`) Fail-Closed State Machine ---


def test_idea_loop_compile_and_manage_skills_discovery(tmp_path):
    src = LOOP_SCRIPT.read_text(encoding="utf-8")
    compile(src, str(LOOP_SCRIPT), "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)

    mgr_path = SUITE_ROOT / "scripts" / "manage_skills.py"
    if not mgr_path.is_file():
        pytest.skip("manage_skills.py lives in the packaged repo root")

    spec = importlib.util.spec_from_file_location("manage_skills", str(mgr_path))
    mgr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mgr)
    assert "idea-falsification-loop" in mgr.PUBLIC_SKILL_DIRS

    dst = tmp_path / "host_skills"
    dst.mkdir()
    (dst / "local_config.yaml").write_text("keep: true\n", encoding="utf-8")

    class _Args:
        target = str(dst)

    assert mgr.cmd_install(_Args()) == 0
    assert (dst / "idea-falsification-loop" / "SKILL.md").is_file()
    assert (dst / "idea-falsification-loop" / "scripts" / "run_idea_loop.py").is_file()
    assert (dst / "local_config.yaml").read_text(encoding="utf-8") == "keep: true\n"


def test_idea_loop_max_rounds_cap_and_blocked_offline_halt(tmp_path, monkeypatch):
    def noop_agent(prompt, schema, role, type_name, model):
        raise AssertionError("Should fail validation before invoking any agent")

    for bad_rounds in (0, 6):
        with pytest.raises(ValueError, match="hard cap"):
            _run_workflow_script(
                LOOP_SCRIPT,
                {"problem_space": "Sparse eigensolvers", "domain": "numerical linear algebra", "max_rounds": bad_rounds},
                noop_agent,
                monkeypatch,
                cwd=tmp_path,
            )

    # Offline search on hard-novelty track -> immediate BLOCKED_OFFLINE halt at Round 1
    gen_rounds = []

    def fake_offline(prompt, schema, role, type_name, model):
        if "Idea Generator" in (role or ""):
            gen_rounds.append(role)
            return {
                "idea_title": "Offline Idea 1",
                "core_mechanism": "m",
                "exact_claim": "c",
                "why_cheap_baseline_fails": "b",
                "day1_falsification_test": "t",
                "non_overlap_attestation": "Initial proposal",
                "pitch_markdown": "Pitch 1",
            }
        if "scout_id='literature_novelty_strategist'" in prompt:
            return {
                "scout_id": "literature_novelty_strategist",
                "scout_role": role,
                "summary": "offline",
                "fatal_blocker_count": 0,
                "key_risks": [],
                "live_search_status": "blocked_or_offline",
                "novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR",
                "irreducible_novelty_wedge": "w",
                "prior_art_hits": [],
                "referee2_premortem": "Two sentences.",
                "pivot_options": [],
            }
        sid = "baseline_feasibility_killer" if "baseline_feasibility_killer" in prompt else "theory_limits_critic"
        out = {"scout_id": sid, "scout_role": role, "summary": "ok", "fatal_blocker_count": 0, "key_risks": []}
        if sid == "baseline_feasibility_killer":
            out.update({"strongest_cheap_baseline": "b", "day1_pilots": []})
        else:
            out.update({"scaling_and_bounds_summary": "s", "predicted_failure_modes": []})
        return out

    data, _ = _run_workflow_script(
        LOOP_SCRIPT,
        {
            "problem_space": "Sparse eigensolvers",
            "domain": "numerical linear algebra",
            "track": "numerical_algorithm",
            "max_rounds": 3,
            "run_day1_pilot": False,
        },
        fake_offline,
        monkeypatch,
        cwd=tmp_path,
    )
    assert data["terminal_status"] == "BLOCKED_OFFLINE"
    assert data["rounds_run"] == 1
    assert len(gen_rounds) == 1
    assert data["survivor"] is None


def test_idea_loop_graveyard_constraints_propagation_overlay_suppression_and_cutoff(tmp_path, monkeypatch):
    _write_lab_overlay(tmp_path)
    gen_prompts = []
    lit_prompts = []
    round_num = {"n": 0}

    def fake_agent(prompt, schema, role, type_name, model):
        if "Idea Generator" in (role or ""):
            round_num["n"] += 1
            gen_prompts.append(prompt)
            r = round_num["n"]
            return {
                "idea_title": f"Candidate_R{r}",
                "core_mechanism": f"mech_{r}",
                "exact_claim": f"claim_{r}",
                "why_cheap_baseline_fails": "baseline trap",
                "day1_falsification_test": "<60s CPU toy test",
                "non_overlap_attestation": "distinct" if r > 1 else "Initial proposal",
                "pitch_markdown": f"Pitch for Candidate_R{r}",
            }
        if "Pivot Red-Team" in (role or ""):
            return {
                "live_search_status": "searched_live",
                "summary": "0/1 survived",
                "pivot_audit": [
                    {
                        "pivot_title": "R1_Weak_Pivot",
                        "strongest_cheap_baseline": "15-line Krylov CRN",
                        "primary_math_or_scaling_trap": "Winner-curse bias O(sqrt(log M / N))",
                        "pivot_verdict": "DROP_PIVOT",
                        "one_line_patch": "N/A",
                    }
                ],
                "design_space_constraints": [
                    "Must beat 15-line Krylov CRN on total matvec count.",
                    "Must enforce strict sample splitting to avoid winner-curse bias.",
                ],
            }
        if "scout_id='literature_novelty_strategist'" in prompt:
            lit_prompts.append(prompt)
            if round_num["n"] == 1:
                return {
                    "scout_id": "literature_novelty_strategist",
                    "scout_role": role,
                    "summary": "Scooped in Round 1",
                    "fatal_blocker_count": 1,
                    "key_risks": [],
                    "live_search_status": "searched_live",
                    "novelty_verdict": "LIKELY_SCOOPED_OR_SUBSUMED",
                    "irreducible_novelty_wedge": "none",
                    "prior_art_hits": [],
                    "referee2_premortem": "Scooped.",
                    "pivot_options": [{"pivot_title": "R1_Weak_Pivot", "core_twist": "t", "why_stronger": "w", "theorem_or_experiment_hook": "h"}],
                }
            return {
                "scout_id": "literature_novelty_strategist",
                "scout_role": role,
                "summary": "Clear wedge in Round 2",
                "fatal_blocker_count": 0,
                "key_risks": [],
                "live_search_status": "searched_live",
                "novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR",
                "irreducible_novelty_wedge": "unique wedge",
                "prior_art_hits": [],
                "referee2_premortem": "Check conditioning.",
                "pivot_options": [],
            }
        sid = "baseline_feasibility_killer" if "baseline_feasibility_killer" in prompt else "theory_limits_critic"
        fatal = 1 if round_num["n"] == 1 else 0
        out = {"scout_id": sid, "scout_role": role, "summary": f"{sid} r{round_num['n']}", "fatal_blocker_count": fatal, "key_risks": []}
        if sid == "baseline_feasibility_killer":
            out.update({"strongest_cheap_baseline": "15-line Krylov CRN", "day1_pilots": []})
        else:
            out.update({"scaling_and_bounds_summary": "s", "predicted_failure_modes": []})
        return out

    data, _ = _run_workflow_script(
        LOOP_SCRIPT,
        {
            "problem_space": "Exoplanet RV sparse periodogram acceleration",
            "domain": "astrophysics / exoplanet radial-velocity",
            "track": "numerical_algorithm",
            "max_rounds": 4,
            "run_day1_pilot": False,
            "cutoff_year": 2024,
        },
        fake_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    assert data["terminal_status"] == "SURVIVOR_FOUND"
    assert data["rounds_run"] == 2
    assert data["survivor"]["idea_title"] == "Candidate_R2"
    assert len(data["graveyard"]) == 1
    assert data["graveyard"][0]["idea_title"] == "Candidate_R1"
    # Round 2 Generator received GRAVEYARD + accumulated constraints + anti-repackaging rule
    assert "Candidate_R1" in gen_prompts[1]
    assert "Must beat 15-line Krylov CRN on total matvec count." in gen_prompts[1]
    assert "STRICTLY BAN repackaging" in gen_prompts[1]
    # Cross-domain skip_local_overlay="auto" suppressed lab overlay in both loop & delegated screen_idea.py
    assert data["local_overlay_loaded"]["applied"] is False
    assert data["local_overlay_loaded"]["skipped_reason"] == "cross_domain_override"
    for p in gen_prompts + lit_prompts:
        assert "Quantum lab sentinel" not in p
        assert "PRX Quantum" not in p
    # cutoff_year=2024 passed cleanly into screen_idea.py
    assert data["cutoff_year"] == 2024
    assert all("2024-12-31" in p for p in lit_prompts)


def test_idea_loop_day1_pilot_fail_closed_stage0_stage1a_and_exhausted(tmp_path, monkeypatch):
    # Scenario A: 3 rounds with run_day1_pilot=True
    #   Round 1: Stage 0 blocked_by_permission -> rejected to GRAVEYARD (no same-round patch)
    #   Round 2: Stage 0 passes, Stage 1A p0_count=1 -> rejected to GRAVEYARD
    #   Round 3: Stage 0 passes + Stage 1A MECHANISM_SOLID_PARITY_FIX_NEEDED with p0_count=0 -> SURVIVOR_FOUND
    r_state = {"n": 0}

    def fake_pilot_loop(prompt, schema, role, type_name, model):
        if "Idea Generator" in (role or ""):
            r_state["n"] += 1
            r = r_state["n"]
            return {
                "idea_title": f"PilotIdea_R{r}",
                "core_mechanism": "m",
                "exact_claim": "c",
                "why_cheap_baseline_fails": "b",
                "day1_falsification_test": "t",
                "non_overlap_attestation": "distinct",
                "pitch_markdown": f"Pitch R{r}",
            }
        if "scout_id='literature_novelty_strategist'" in prompt:
            return {
                "scout_id": "literature_novelty_strategist",
                "scout_role": role,
                "summary": "clear",
                "fatal_blocker_count": 0,
                "key_risks": [],
                "live_search_status": "searched_live",
                "novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR",
                "irreducible_novelty_wedge": "w",
                "prior_art_hits": [],
                "referee2_premortem": "Check scaling.",
                "pivot_options": [],
            }
        if "scout_id='baseline_feasibility_killer'" in prompt or "scout_id='theory_limits_critic'" in prompt:
            sid = "baseline_feasibility_killer" if "baseline_feasibility_killer" in prompt else "theory_limits_critic"
            out = {"scout_id": sid, "scout_role": role, "summary": "ok", "fatal_blocker_count": 0, "key_risks": []}
            if sid == "baseline_feasibility_killer":
                out.update({"strongest_cheap_baseline": "b", "day1_pilots": []})
            else:
                out.update({"scaling_and_bounds_summary": "s", "predicted_failure_modes": []})
            return out
        if "Day-1 Pilot Builder" in (role or ""):
            return {
                "script_path": "",
                "report_path": "",
                "repro_command": "python pilot.py",
                "smoke_command": "python pilot.py --smoke",
                "runtime_seconds": 12.5,
                "toy_comparison_summary": "2.4x faster than baseline",
                "failure_boundary_conditions": "Breaks for dense rank-1 matrices",
                "pilot_status": "completed_under_60s",
            }
        if "reviewer_id='code_math_auditor'" in prompt:
            ex = "blocked_by_permission" if r_state["n"] == 1 else "executed_passed"
            return {
                "reviewer_id": "code_math_auditor",
                "reviewer_role": role,
                "summary": "s0",
                "findings": [],
                "stage0_verdict": "ALIGNED_FAIL_LOUD",
                "p0_p1_count": 0,
                "stage0_closed": True,
                "execution_status": ex,
            }
        if "reviewer_id='baseline_killer'" in prompt:
            if r_state["n"] == 2:
                return {
                    "reviewer_id": "baseline_killer",
                    "reviewer_role": role,
                    "summary": "P0 handicap",
                    "findings": [],
                    "baseline_verdict": "MECHANISM_SOLID_PARITY_FIX_NEEDED",
                    "p0_count": 1,
                    "p0_p1_count": 1,
                    "stage1a_closed": False,
                }
            return {
                "reviewer_id": "baseline_killer",
                "reviewer_role": role,
                "summary": "Discovery with minor P1 table tweak",
                "findings": [],
                "baseline_verdict": "MECHANISM_SOLID_PARITY_FIX_NEEDED",
                "p0_count": 0,
                "p0_p1_count": 1,
                "stage1a_closed": False,
            }
        raise AssertionError(f"Unexpected role {role}")

    data_a, _ = _run_workflow_script(
        LOOP_SCRIPT,
        {
            "problem_space": "Fast sparse preconditioning",
            "domain": "numerical linear algebra",
            "track": "numerical_algorithm",
            "max_rounds": 3,
            "run_day1_pilot": True,
        },
        fake_pilot_loop,
        monkeypatch,
        cwd=tmp_path,
    )
    assert data_a["terminal_status"] == "SURVIVOR_FOUND"
    assert data_a["rounds_run"] == 3
    assert [g["killed_at"] for g in data_a["graveyard"]] == [
        "stage0_code_math_alignment",
        "stage1a_baseline_killer",
    ]
    assert data_a["survivor"]["idea_title"] == "PilotIdea_R3"
    assert data_a["survivor"]["stage0_gate"]["stage0_closed"] is True
    assert data_a["survivor"]["stage1a_gate"]["p0_count"] == 0

    # Scenario B: Exhausted after max_rounds=2 -> EXHAUSTED_NO_SURVIVOR with consolidated graveyard
    r_state["n"] = 0
    data_b, _ = _run_workflow_script(
        LOOP_SCRIPT,
        {
            "problem_space": "Fast sparse preconditioning",
            "domain": "numerical linear algebra",
            "track": "numerical_algorithm",
            "max_rounds": 2,
            "run_day1_pilot": True,
        },
        fake_pilot_loop,
        monkeypatch,
        cwd=tmp_path,
    )
    assert data_b["terminal_status"] == "EXHAUSTED_NO_SURVIVOR"
    assert data_b["rounds_run"] == 2
    assert data_b["survivor"] is None
    assert len(data_b["graveyard"]) == 2


def test_student_reviewer_opt_in_strict_offline_blinding_and_backgrounds(tmp_path, monkeypatch):
    # Setup lab overlay with default_student_background = stem_plus_intro_qm
    overlay_dir = tmp_path / ".agents" / "skills"
    overlay_dir.mkdir(parents=True)
    (overlay_dir / "local_config.yaml").write_text(
        'default_domain: "quantum chemistry / quantum algorithms"\n'
        'default_student_background: "stem_plus_intro_qm"\n',
        encoding="utf-8",
    )
    (overlay_dir / "local_overlay.md").write_text("SECRET_LAB_PRIOR_SENTINEL\n", encoding="utf-8")

    main_tex = tmp_path / "manuscript.tex"
    si_tex = tmp_path / "supplement.tex"
    main_pdf = tmp_path / "manuscript.pdf"
    extra_code = tmp_path / "solver.py"
    main_tex.write_text("We write $H|\\psi\\rangle = E|\\psi\\rangle$.\n", encoding="utf-8")
    si_tex.write_text("Appendix derivation.\n", encoding="utf-8")
    main_pdf.write_bytes(b"%PDF-1.4\n")
    extra_code.write_text("try:\n    x = 1\nexcept:\n    pass\n", encoding="utf-8")

    captured = {}

    def fake_agent(prompt, schema, role, type_name, model):
        captured["prompt"] = prompt
        captured["schema"] = schema
        captured["role"] = role
        captured["type_name"] = type_name
        captured["model"] = model
        return {
            "reviewer_id": "student_reviewer",
            "reviewer_role": role,
            "summary": "Found one broken sign and one undefined norm.",
            "self_containment_summary": "Mostly clear except Eq. (4) sign and norm definition.",
            "undefined_or_ambiguous_symbols": [
                {
                    "symbol_or_term": "||H||",
                    "first_location": "Sec. II, Eq. (2)",
                    "what_is_missing": "norm_or_convention",
                    "blocking_question": "Is ||H|| the spectral, Frobenius, or 1-norm?",
                }
            ],
            "derivation_breaks": [
                {
                    "location": "Sec. II, Eq. (3) -> Eq. (4)",
                    "break_type": "broken_algebra_or_sign",
                    "lhs_to_rhs_quote": "-[A,B] = [A,B]",
                    "exact_gap_or_error": "Sign flipped when reversing commutator order.",
                    "what_is_needed_to_verify": "Fix sign or show [A,B]=0.",
                }
            ],
            # Advisory reviewer must NOT auto-block stage_gate even with essential finding
            "findings": [
                {
                    "priority": "essential",
                    "category": "derivation_break",
                    "location": "Eq. (4)",
                    "issue": "Sign flip",
                    "why_it_matters": "Invalidates bound",
                    "author_question_or_placeholder": "[AUTHOR: verify sign in Eq. (4)]",
                }
            ],
        }

    # 1. Opt-in via reviewers with agent_type="self" (must stay hard-pinned to offline "research"!)
    data_in_domain, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {
            "stage": "stage2a",
            "reviewers": ["student_reviewer"],
            "agent_type": "self",
            "domain": "quantum chemistry / variational eigensolvers",
            "target_venue": "PRX Quantum",
            "report": [str(main_tex), str(si_tex)],
            "reader_report": [str(main_pdf)],
            "extra_files": [str(extra_code)],
        },
        fake_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    assert captured["type_name"] == "research"
    assert captured["model"] == "inherit"
    assert data_in_domain["reviewer_agent_types"]["student_reviewer"] == "research"
    assert data_in_domain["student_background"] == "stem_plus_intro_qm"
    assert data_in_domain["stage_gate"]["ready_to_advance"] is True
    assert data_in_domain["stage_gate"]["total_p0_p1_count"] == 0
    # Strict blinding checks: no domain/venue/overlay/code/lint/PDF
    p = captured["prompt"]
    assert "STRICT OFFLINE / NO-INTERNET RULE" in p
    assert "domain intentionally withheld" in p
    assert "variational eigensolvers" not in p
    assert "Research domain: quantum" not in p
    assert "PRX Quantum" not in p
    assert "SECRET_LAB_PRIOR_SENTINEL" not in p
    assert "solver.py" not in p
    assert "manuscript.pdf" not in p
    assert "manuscript.tex" in p and "supplement.tex" in p
    assert "Dirac bra-ket notation" in p
    assert "Second quantization" in p
    assert set(captured["schema"]["required"]) >= {
        "self_containment_summary",
        "undefined_or_ambiguous_symbols",
        "derivation_breaks",
    }

    # 2. Cross-domain run auto-suppresses local_config's default_student_background -> "stem_sophomore"
    data_cross, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {
            "stage": "stage2a",
            "reviewers": ["student_reviewer"],
            "domain": "astrophysics / exoplanet radial-velocity",
            "student_model": "pro",
            "report": [str(main_tex)],
        },
        fake_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    assert data_cross["student_background"] == "stem_sophomore"
    assert captured["model"] == "pro"
    assert "Dirac bra-ket notation" not in captured["prompt"]
    assert "FIRST 2 YEARS OF UNDERGRADUATE STEM ONLY" in captured["prompt"]

    # 3. Export bridge keeps student_reviewer strictly offline and advisory in gate
    spec = importlib.util.spec_from_file_location("export_panel_mod", str(SUITE_ROOT / "scripts" / "export_panel.py"))
    exp_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exp_mod)
    out_dir = tmp_path / "exported_student"
    manifest = exp_mod.export_prompts(
        "review",
        {
            "stage": "stage2a",
            "reviewers": ["student_reviewer"],
            "agent_type": "self",
            "report": [str(main_tex)],
            "student_background": "stem_sophomore",
        },
        out_dir,
        cwd=tmp_path,
    )
    assert manifest["agent_count"] == 1
    assert manifest["agents"][0]["id"] == "student_reviewer"
    assert manifest["agents"][0]["requires_web_search"] is False
    assert manifest["agents"][0]["forbid_web_search"] is True
    assert manifest["agents"][0]["recommended_model"] == "inherit"
    gate = exp_mod.evaluate_gate(
        "stage2a",
        [
            {
                "reviewer_id": "student_reviewer",
                "findings": [{"priority": "essential", "issue": "Sign flip"}],
            }
        ],
    )
    assert gate["ready_to_advance"] is True
    assert gate["total_p0_p1_count"] == 0

    # 4. Invalid student_background fails loud
    with pytest.raises(ValueError, match="Unsupported student_background"):
        _run_workflow_script(
            REVIEW_SCRIPT,
            {
                "stage": "stage2a",
                "reviewers": ["student_reviewer"],
                "student_background": "phd_specialist",
                "report": [str(main_tex)],
            },
            fake_agent,
            monkeypatch,
            cwd=tmp_path,
        )









# --- 10. Stage 1A Parallel Blind Trio, SAVINGS_ORIGIN_SCHEMA & Composite Gate ---


def test_stage1a_savings_origin_schema_exclusion_fences_and_composite_gate(tmp_path, monkeypatch):
    # 1. Verify AST-level SAVINGS_ORIGIN_SCHEMA and standalone skill frontmatter compliance
    src = REVIEW_SCRIPT.read_text(encoding="utf-8")
    compile(src, str(REVIEW_SCRIPT), "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
    tree = ast.parse(src)
    so_assigns = [
        n
        for n in tree.body
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "SAVINGS_ORIGIN_SCHEMA" for t in n.targets)
    ]
    assert len(so_assigns) == 1
    so_skill = SUITE_ROOT / "savings-origin-audit" / "SKILL.md"
    assert so_skill.is_file()
    so_text = so_skill.read_text(encoding="utf-8")
    fm = so_text.split("---", 2)[1]
    assert "name: savings-origin-audit" in fm
    # Frontmatter description must stay strictly under the 1,024-char Agent Skills cap
    assert len(fm) < 1024

    # 2. Case A — PASS_WITH_SCOPE_TRIM (Honest mixed-origin paper: savings_origin_auditor SCOPED_MIXED_ORIGIN with surviving wedge,
    #    theory_mechanism_critic LOCAL_THEORY_GAPS p0=0, even if baseline_killer flags localized P0/P1 -> allows Stage 1B and anchors novelty_strategist!)
    seen_prompts = {}
    seen_schemas = {}

    def fake_mixed_origin(prompt, schema, role, type_name, model):
        if "reviewer_id='baseline_killer'" in prompt:
            seen_prompts["r7"] = prompt
            seen_schemas["r7"] = schema
            return {
                "reviewer_id": "baseline_killer",
                "reviewer_role": role,
                "summary": "Localized missing 2x2 cell on largest size.",
                "findings": [
                    {
                        "priority": "essential",
                        "category": "P0_missing_cell",
                        "location": "Table 2",
                        "issue": "Missing IG-SE-CS cell on 16q CAS",
                        "why_it_matters": "Isolates sharing vs splitting",
                        "author_question_or_placeholder": "[AUTHOR: add cell]",
                    }
                ],
                "baseline_verdict": "HANDICAPPED_BASELINE_RERUN_REQUIRED",
                "p0_count": 1,
                "p0_p1_count": 1,
                "stage1a_closed": False,
            }
        if "reviewer_id='theory_mechanism_critic'" in prompt:
            seen_prompts["r8"] = prompt
            seen_schemas["r8"] = schema
            return {
                "reviewer_id": "theory_mechanism_critic",
                "reviewer_role": role,
                "summary": "Core inequalities mathematically valid; localized asymptotic caveat.",
                "findings": [
                    {
                        "priority": "essential",
                        "category": "scaling_caveat",
                        "location": "Sec 4.1",
                        "issue": "Static library degrades at 16q",
                        "why_it_matters": "Asymptotic scope",
                        "author_question_or_placeholder": "[AUTHOR: scope claim]",
                    }
                ],
                "theory_verdict": "LOCAL_THEORY_GAPS",
                "p0_count": 0,
                "p0_p1_count": 1,
            }
        if "reviewer_id='savings_origin_auditor'" in prompt:
            seen_prompts["r13"] = prompt
            seen_schemas["r13"] = schema
            return {
                "reviewer_id": "savings_origin_auditor",
                "reviewer_role": role,
                "summary": "2x STO-3G sharing+splitting and 4.8x untied rho=0.1 survive; 18.6x tie-cap needs scope trim.",
                "findings": [],
                "savings_origin_ledger": [
                    {
                        "claim": "2.1x exact-selection shot reduction on 8-14q STO-3G",
                        "origin_buckets": {
                            "bucket1_mechanism_A": "Shared FC grouping + convex splitting",
                            "bucket2_compromise_B": "None at rho=0",
                            "bucket2_compromise_class": "none",
                            "bucket3_second_ledger_C": "FW solver + cov RAM + readout CZ (all disclosed in Sec 4.3)",
                            "bucket3_ledger_class": "C1_shrinks_gain",
                        },
                        "paid_or_compromised_budget": "96-117 s FW + ~30 GB RAM on 16q CAS; 6.9-44.2 CZ",
                        "disclosed_and_scoped": True,
                        "disclosure_evidence": "Sec 4.3 and Table 2",
                        "residual_survival": "SURVIVES_IN_SCOPED_REGIME",
                    },
                    {
                        "claim": "18.6x cumulative trajectory savings at rho=0.1",
                        "origin_buckets": {
                            "bucket1_mechanism_A": "None",
                            "bucket2_compromise_B": "Relaxed exact argmax -> 90%-argmax (4.8x untied, preserves exact iterations)",
                            "bucket2_compromise_class": "B1_bounded_disclosed",
                            "bucket3_second_ledger_C": "Exact symmetry ties hit 10^10 cap at rho=0",
                            "bucket3_ledger_class": "C1_shrinks_gain",
                        },
                        "paid_or_compromised_budget": "10% local gradient slack + cap-amplified denominator",
                        "disclosed_and_scoped": True,
                        "disclosure_evidence": "Sec 4.2 notes 94% cap share and 4.8x untied",
                        "residual_survival": "SHRINKS_MATERIALLY",
                    },
                ],
                "overall_ledger_verdict": "SCOPED_MIXED_ORIGIN",
                "p0_count": 0,
                "p0_p1_count": 1,
            }
        if "reviewer_id='novelty_strategist'" in prompt:
            seen_prompts["r9"] = prompt
            return {
                "reviewer_id": "novelty_strategist",
                "reviewer_role": role,
                "summary": "Novelty anchored to surviving 2.1x STO-3G + 4.8x untied B1 wedge.",
                "findings": [],
                "live_search_status": "searched_live",
                "novelty_assessment": {
                    "novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR",
                    "target_venue_bar_analysis": "Solid scoped contribution",
                    "irreducible_new_idea": "Shared convex splitting + bounded rho-stopping",
                    "contributions": [],
                },
                "candidate_pivots": [],
            }
        raise AssertionError(f"Unexpected reviewer: {role}")

    data_mixed, logs_mixed = _run_workflow_script(
        REVIEW_SCRIPT,
        {"stage": "stage1", "report_text": "Honest mixed-origin manuscript", "skip_pivot_red_team": True},
        fake_mixed_origin,
        monkeypatch,
        cwd=tmp_path,
    )
    # Schema & exclusion-fence verification
    assert set(seen_schemas["r13"]["required"]) >= {"savings_origin_ledger", "overall_ledger_verdict", "p0_count", "p0_p1_count"}
    assert set(seen_schemas["r8"]["required"]) >= {"theory_verdict", "p0_count", "p0_p1_count"}
    assert "DO NOT REPORT" in seen_prompts["r7"]
    assert "DO NOT REPORT" in seen_prompts["r8"]
    assert "DO NOT REPORT" in seen_prompts["r13"]
    for scan_phrase in (
        "Clairvoyant / Oracle Budget Leaks",
        "Arbitrary-Cap / Invalid-Metric Denominators",
        "Unamortized Upstream / Offline / Secondary Budgets",
        'Anti-"Honesty Penalty"',
        "Confession != Exemption",
        'Unverified External `"See SI"` Pointers Are NOT Disclosed',
        "Evaluate `residual_survival` Against a Non-Handicapped Baseline",
    ):
        assert scan_phrase in seen_prompts["r13"], f"savings_origin_auditor missing mandatory clause: {scan_phrase}"
    assert "mathematically false as written" in seen_prompts["r8"]
    assert "unfixable" not in seen_prompts["r8"].lower()
    # Blindness check: Stage 1A trio never sees each other's outputs; novelty_strategist receives verified residual_survival ledger
    assert "SURVIVES_IN_SCOPED_REGIME" not in seen_prompts["r7"]
    assert "SURVIVES_IN_SCOPED_REGIME" not in seen_prompts["r8"]
    assert "SURVIVES_IN_SCOPED_REGIME" in seen_prompts["r9"]
    assert "SCOPED_MIXED_ORIGIN" in seen_prompts["r9"]
    assert any("Stage 1B Anchoring" in ln for ln in logs_mixed)
    # Composite gate verdict = PASS_WITH_SCOPE_TRIM (honest mixed-origin paper clears Stage 1A -> Stage 1B!)
    g_mixed = data_mixed["stage1a_gate"]
    assert g_mixed["composite_verdict"] == "PASS_WITH_SCOPE_TRIM"
    assert g_mixed["savings_origin_verdict"] == "SCOPED_MIXED_ORIGIN"
    assert g_mixed["can_advance_to_stage1b"] is True
    assert g_mixed["closed"] is False

    # 3. Case B — HARD_BLOCK_COLLAPSED via savings_origin_auditor COLLAPSED_OR_NET_NEGATIVE (even with guard firing on mislabeled verdict)
    def fake_collapsed_r13(prompt, schema, role, type_name, model):
        if "reviewer_id='baseline_killer'" in prompt:
            return {
                "reviewer_id": "baseline_killer",
                "reviewer_role": role,
                "summary": "Zero baselines",
                "findings": [],
                "baseline_verdict": "HANDICAPPED_BASELINE_RERUN_REQUIRED",
                "p0_count": 2,
                "p0_p1_count": 2,
                "stage1a_closed": False,
            }
        if "reviewer_id='theory_mechanism_critic'" in prompt:
            return {
                "reviewer_id": "theory_mechanism_critic",
                "reviewer_role": role,
                "summary": "Broken GRPO objective",
                "findings": [],
                # Deliberately test THEORY_VERDICT_GUARD: non-invalid label with p0_count=1 escalates to FUNDAMENTALLY_INVALID
                "theory_verdict": "LOCAL_THEORY_GAPS",
                "p0_count": 1,
                "p0_p1_count": 1,
            }
        return {
            "reviewer_id": "savings_origin_auditor",
            "reviewer_role": role,
            "summary": "75,200 hidden source evals spent to save 8,900 target evals.",
            "findings": [],
            "savings_origin_ledger": [
                {
                    "claim": "17% pre-training speedup (~8,900 evals saved)",
                    "origin_buckets": {
                        "bucket1_mechanism_A": "none",
                        "bucket2_compromise_B": "none",
                        "bucket2_compromise_class": "none",
                        "bucket3_second_ledger_C": "75,200 uncounted source evaluations",
                        "bucket3_ledger_class": "C2_exceeds_or_inverts_gain",
                    },
                    "paid_or_compromised_budget": "75,200 circuit evaluations (net -66,300 loss)",
                    "disclosed_and_scoped": False,
                    "disclosure_evidence": "Omitted from Sec 3.2 speedup calculation",
                    "residual_survival": "COLLAPSES_OR_NET_NEGATIVE",
                }
            ],
            # Deliberately test SAVINGS_ORIGIN_VERDICT_GUARD: all rows collapsed escalates to COLLAPSED_OR_NET_NEGATIVE
            "overall_ledger_verdict": "SCOPED_MIXED_ORIGIN",
            "p0_count": 0,
            "p0_p1_count": 1,
        }

    data_col, logs_col = _run_workflow_script(
        REVIEW_SCRIPT,
        {"stage": "stage1a", "report_text": "Net-negative hidden-budget paper"},
        fake_collapsed_r13,
        monkeypatch,
        cwd=tmp_path,
    )
    g_col = data_col["stage1a_gate"]
    assert g_col["composite_verdict"] == "HARD_BLOCK_COLLAPSED"
    assert g_col["savings_origin_verdict"] == "COLLAPSED_OR_NET_NEGATIVE"
    assert g_col["theory_verdict"] == "FUNDAMENTALLY_INVALID"
    assert g_col["can_advance_to_stage1b"] is False
    assert g_col["closed"] is False
    assert any("SAVINGS_ORIGIN_VERDICT_GUARD" in ln for ln in logs_col)
    assert any("THEORY_VERDICT_GUARD" in ln for ln in logs_col)

    # 3b. Case B2 — Undisclosed B2/C2 row with p0_count=0 and SHRINKS_MATERIALLY triggers guard -> p0 >= 1 & HARD_BLOCK_COLLAPSED
    def fake_undisclosed_guard(prompt, schema, role, type_name, model):
        if "reviewer_id='baseline_killer'" in prompt:
            return {
                "reviewer_id": "baseline_killer",
                "reviewer_role": role,
                "summary": "Ok",
                "findings": [],
                "baseline_verdict": "SOLID_BASELINE",
                "p0_count": 0,
                "p0_p1_count": 0,
                "stage1a_closed": True,
            }
        if "reviewer_id='theory_mechanism_critic'" in prompt:
            return {
                "reviewer_id": "theory_mechanism_critic",
                "reviewer_role": role,
                "summary": "Ok",
                "findings": [],
                "theory_verdict": "SOUND_WITHIN_SCOPE",
                "p0_count": 0,
                "p0_p1_count": 0,
            }
        return {
            "reviewer_id": "savings_origin_auditor",
            "reviewer_role": role,
            "summary": "Omitted SI classical budget",
            "findings": [],
            "savings_origin_ledger": [
                {
                    "claim": "2x saving",
                    "origin_buckets": {
                        "bucket1_mechanism_A": "Shared grouping",
                        "bucket2_compromise_B": "none",
                        "bucket2_compromise_class": "none",
                        "bucket3_second_ledger_C": "Unprovided SI classical solver cost",
                        "bucket3_ledger_class": "C2_exceeds_or_inverts_gain",
                    },
                    "paid_or_compromised_budget": "Omitted from provided text",
                    "disclosed_and_scoped": False,
                    "disclosure_evidence": "Bare see SI pointer only",
                    "residual_survival": "SHRINKS_MATERIALLY",
                }
            ],
            "overall_ledger_verdict": "SCOPED_MIXED_ORIGIN",
            "p0_count": 0,
            "p0_p1_count": 1,
        }

    data_ug, logs_ug = _run_workflow_script(
        REVIEW_SCRIPT,
        {"stage": "stage1a", "report_text": "Redacted SI paper"},
        fake_undisclosed_guard,
        monkeypatch,
        cwd=tmp_path,
    )
    g_ug = data_ug["stage1a_gate"]
    assert g_ug["savings_origin_p0_count"] >= 1
    assert g_ug["savings_origin_verdict"] == "COLLAPSED_OR_NET_NEGATIVE"
    assert g_ug["composite_verdict"] == "HARD_BLOCK_COLLAPSED"
    assert any("undisclosed B2/C2/collapsed" in ln for ln in logs_ug)

    # 3c. Case B3 — SCOPED_MIXED_ORIGIN with a surviving wedge BUT savings_origin_p0_count > 0 (e.g., redacted
    # hidden second ledgers) MUST still hard-block Stage 1B (never slip into PASS_WITH_SCOPE_TRIM).
    def fake_r13_p0_with_surviving_wedge(prompt, schema, role, type_name, model):
        if "reviewer_id='baseline_killer'" in prompt:
            return {
                "reviewer_id": "baseline_killer",
                "reviewer_role": role,
                "summary": "Missing parity",
                "findings": [],
                "baseline_verdict": "HANDICAPPED_BASELINE_RERUN_REQUIRED",
                "p0_count": 3,
                "p0_p1_count": 3,
                "stage1a_closed": False,
            }
        if "reviewer_id='theory_mechanism_critic'" in prompt:
            return {
                "reviewer_id": "theory_mechanism_critic",
                "reviewer_role": role,
                "summary": "Local gaps",
                "findings": [],
                "theory_verdict": "LOCAL_THEORY_GAPS",
                "p0_count": 0,
                "p0_p1_count": 2,
            }
        return {
            "reviewer_id": "savings_origin_auditor",
            "reviewer_role": role,
            "summary": "Core mechanism survives but classical/hardware ledgers redacted",
            "findings": [
                {
                    "category": "bucket3_omitted_ledger",
                    "priority": "essential",
                    "location": "Main",
                    "issue": "Classical & hardware ledgers deferred to unprovided SI",
                    "suggested_fix": "Provide costs inline",
                    "author_question_or_placeholder": "[AUTHOR: report costs]",
                }
            ],
            "savings_origin_ledger": [
                {
                    "claim": "2x fixed-state saving",
                    "origin_buckets": {
                        "bucket1_mechanism_A": "Shared contexts",
                        "bucket2_compromise_B": "none",
                        "bucket2_compromise_class": "none",
                        "bucket3_second_ledger_C": "Unprovided SI classical ledger",
                        "bucket3_ledger_class": "C1_shrinks_gain",
                    },
                    "paid_or_compromised_budget": "Omitted classical time/RAM",
                    "disclosed_and_scoped": False,
                    "disclosure_evidence": "Bare 'see SI' with no SI provided",
                    "residual_survival": "SURVIVES_IN_SCOPED_REGIME",
                }
            ],
            "overall_ledger_verdict": "SCOPED_MIXED_ORIGIN",
            "p0_count": 3,
            "p0_p1_count": 6,
        }

    data_redacted, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {"stage": "stage1a", "report_text": "Redacted clone with surviving core wedge"},
        fake_r13_p0_with_surviving_wedge,
        monkeypatch,
        cwd=tmp_path,
    )
    g_redacted = data_redacted["stage1a_gate"]
    assert g_redacted["savings_origin_verdict"] == "SCOPED_MIXED_ORIGIN"
    assert g_redacted["savings_origin_p0_count"] == 3
    assert g_redacted["composite_verdict"] == "HARD_BLOCK_COLLAPSED"
    assert g_redacted["can_advance_to_stage1b"] is False

    # 4. Case C — CLEAN_PASS when all Stage 1A reviewers clear with 0 P0/P1 and CLEAN_CONSERVED
    def fake_clean(prompt, schema, role, type_name, model):
        if "reviewer_id='baseline_killer'" in prompt:
            return {
                "reviewer_id": "baseline_killer",
                "reviewer_role": role,
                "summary": "Solid",
                "findings": [],
                "baseline_verdict": "SOLID_BASELINE",
                "p0_count": 0,
                "p0_p1_count": 0,
                "stage1a_closed": True,
            }
        if "reviewer_id='theory_mechanism_critic'" in prompt:
            return {
                "reviewer_id": "theory_mechanism_critic",
                "reviewer_role": role,
                "summary": "Sound",
                "findings": [],
                "theory_verdict": "SOUND_WITHIN_SCOPE",
                "p0_count": 0,
                "p0_p1_count": 0,
            }
        return {
            "reviewer_id": "savings_origin_auditor",
            "reviewer_role": role,
            "summary": "Clean conserved gain",
            "findings": [],
            "savings_origin_ledger": [
                {
                    "claim": "4x variance reduction",
                    "origin_buckets": {
                        "bucket1_mechanism_A": "Exact symmetry block diagonalization",
                        "bucket2_compromise_B": "none",
                        "bucket2_compromise_class": "none",
                        "bucket3_second_ledger_C": "none",
                        "bucket3_ledger_class": "none",
                    },
                    "paid_or_compromised_budget": "O(N) negligible classical overhead",
                    "disclosed_and_scoped": True,
                    "disclosure_evidence": "Table 1",
                    "residual_survival": "SURVIVES_IN_SCOPED_REGIME",
                }
            ],
            "overall_ledger_verdict": "CLEAN_CONSERVED",
            "p0_count": 0,
            "p0_p1_count": 0,
        }

    data_clean, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {"stage": "stage1a", "report_text": "Clean paper"},
        fake_clean,
        monkeypatch,
        cwd=tmp_path,
    )
    g_clean = data_clean["stage1a_gate"]
    assert g_clean["composite_verdict"] == "CLEAN_PASS"
    assert g_clean["closed"] is True
    assert g_clean["can_advance_to_stage1b"] is True

    # 5. Standalone stage1b honors explicit stage1a_ledger forwarding into novelty_strategist
    seen_s1b = {}

    def fake_s1b(prompt, schema, role, type_name, model):
        seen_s1b["r9"] = prompt
        return {
            "reviewer_id": "novelty_strategist",
            "reviewer_role": role,
            "summary": "ok",
            "findings": [],
            "live_search_status": "searched_live",
            "novelty_assessment": {
                "novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR",
                "target_venue_bar_analysis": "ok",
                "irreducible_new_idea": "ok",
                "contributions": [],
            },
            "candidate_pivots": [],
        }

    _run_workflow_script(
        REVIEW_SCRIPT,
        {
            "stage": "stage1b",
            "report_text": "Draft",
            "stage1a_ledger": "Overall Ledger Verdict (savings_origin_auditor): SCOPED_MIXED_ORIGIN — 2.1x survives on STO-3G",
            "skip_pivot_red_team": True,
        },
        fake_s1b,
        monkeypatch,
        cwd=tmp_path,
    )
    assert "SCOPED_MIXED_ORIGIN — 2.1x survives on STO-3G" in seen_s1b["r9"]

    # 6. export_panel.py composite Stage 1A gate mirrors PASS_WITH_SCOPE_TRIM vs HARD_BLOCK_COLLAPSED
    spec = importlib.util.spec_from_file_location("export_panel_stage1a", str(SUITE_ROOT / "scripts" / "export_panel.py"))
    ep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ep)
    g_exp_trim = ep.evaluate_gate(
        "stage1a",
        [
            {"reviewer_id": "baseline_killer", "baseline_verdict": "HANDICAPPED_BASELINE_RERUN_REQUIRED", "p0_count": 1, "p0_p1_count": 1},
            {"reviewer_id": "theory_mechanism_critic", "theory_verdict": "LOCAL_THEORY_GAPS", "p0_count": 0, "p0_p1_count": 1},
            {
                "reviewer_id": "savings_origin_auditor",
                "overall_ledger_verdict": "SCOPED_MIXED_ORIGIN",
                "p0_count": 0,
                "p0_p1_count": 1,
                "savings_origin_ledger": [{"residual_survival": "SURVIVES_IN_SCOPED_REGIME"}],
            },
        ],
    )
    assert g_exp_trim["stage1a_composite_gate"]["composite_verdict"] == "PASS_WITH_SCOPE_TRIM"
    assert g_exp_trim["stage1a_composite_gate"]["can_advance_to_stage1b"] is True

    g_exp_block = ep.evaluate_gate(
        "stage1a",
        [
            {"reviewer_id": "baseline_killer", "baseline_verdict": "SOLID_BASELINE", "p0_count": 0, "p0_p1_count": 0},
            {"reviewer_id": "theory_mechanism_critic", "theory_verdict": "SOUND_WITHIN_SCOPE", "p0_count": 0, "p0_p1_count": 0},
            {
                "reviewer_id": "savings_origin_auditor",
                "overall_ledger_verdict": "COLLAPSED_OR_NET_NEGATIVE",
                "p0_count": 1,
                "p0_p1_count": 1,
                "savings_origin_ledger": [{"residual_survival": "COLLAPSES_OR_NET_NEGATIVE"}],
            },
        ],
    )
    assert g_exp_block["stage1a_composite_gate"]["composite_verdict"] == "HARD_BLOCK_COLLAPSED"
    assert g_exp_block["stage1a_composite_gate"]["can_advance_to_stage1b"] is False

    g_exp_r13_p0 = ep.evaluate_gate(
        "stage1a",
        [
            {"reviewer_id": "baseline_killer", "baseline_verdict": "HANDICAPPED_BASELINE_RERUN_REQUIRED", "p0_count": 3, "p0_p1_count": 3},
            {"reviewer_id": "theory_mechanism_critic", "theory_verdict": "LOCAL_THEORY_GAPS", "p0_count": 0, "p0_p1_count": 2},
            {
                "reviewer_id": "savings_origin_auditor",
                "overall_ledger_verdict": "SCOPED_MIXED_ORIGIN",
                "p0_count": 3,
                "p0_p1_count": 6,
                "savings_origin_ledger": [{"residual_survival": "SURVIVES_IN_SCOPED_REGIME"}],
            },
        ],
    )
    assert g_exp_r13_p0["stage1a_composite_gate"]["composite_verdict"] == "HARD_BLOCK_COLLAPSED"
    assert g_exp_r13_p0["stage1a_composite_gate"]["can_advance_to_stage1b"] is False


def test_manuscript_clarity_audit_standalone_workflow_and_fail_closed_gate(tmp_path, monkeypatch):
    """Verify standalone manuscript-clarity-audit workflow routing, SI-only selection, diff truncation, and fail-closed gate."""
    # 0. Top-level-await syntax check
    compile(CLARITY_SCRIPT.read_text(encoding="utf-8"), str(CLARITY_SCRIPT), "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)

    main_tex = tmp_path / "manuscript.tex"
    si_tex = tmp_path / "SI1.tex"
    main_pdf = tmp_path / "manuscript.pdf"
    si_pdf = tmp_path / "supplements.pdf"
    refs_bib = tmp_path / "refs.bib"
    main_tex.write_text("\\section{Intro}\nMain text claim.\n", encoding="utf-8")
    si_tex.write_text("\\section{S1}\nSI details.\n", encoding="utf-8")
    main_pdf.write_bytes(b"%PDF-1.4\n")
    si_pdf.write_bytes(b"%PDF-1.4\n")
    refs_bib.write_text("@article{ref1, title={Test Method}}\n", encoding="utf-8")

    # 1. Dual-pass review: advisory standard+Clarity only -> MINOR_CLARITY_POLISH (ready_before_main_verification=True)
    seen_prompts = {}

    def _advisory_agent(prompt, schema, role, type_name, model):
        if "clarity_main_auditor" in prompt:
            seen_prompts["main"] = prompt
            return {
                "pass_id": "clarity_main_auditor",
                "pass_role": role,
                "summary": "One minor clarity polish item.",
                "clarity_verdict": "MINOR_CLARITY_POLISH",
                "highest_priority_count": 0,
                "findings": [
                    {
                        "priority": "standard",
                        "action_tag": "Clarity",
                        "lens": "figures_and_reading_economy",
                        "section_group": "figures_and_reading_economy",
                        "location": "Fig. 1",
                        "verbatim_quote": "caption text",
                        "diagnosis": "Could signpost metric earlier.",
                        "concrete_edit_or_author_check": "Add metric name in first sentence.",
                    }
                ],
            }
        seen_prompts["si"] = prompt
        return {
            "pass_id": "clarity_si_auditor",
            "pass_role": role,
            "summary": "Clean SI.",
            "clarity_verdict": "PASS_CLEAN",
            "highest_priority_count": 0,
            "findings": [],
        }

    out, _ = _run_workflow_script(
        CLARITY_SCRIPT,
        {
            "report": [str(main_tex), str(si_tex)],
            "pdf_files": [str(main_pdf), str(si_pdf)],
            "bib_files": [str(refs_bib)],
        },
        _advisory_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    assert out["passes_run"] == ["clarity_main_auditor", "clarity_si_auditor"]
    assert str(si_tex) in out["si_files"] and str(main_tex) in out["main_files"]
    assert "refs.bib" in seen_prompts["main"] and "refs.bib" in seen_prompts["si"]
    gate = out["raw_subagent_gate"]
    assert gate["overall_verdict"] == "MINOR_CLARITY_POLISH"
    assert gate["total_blocking_count"] == 0
    assert gate["total_advisory_count"] == 1
    assert gate["ready_before_main_verification"] is True

    # 2. SI-only run selects only clarity_si_auditor; None result fails closed to AUDIT_INCOMPLETE
    out_si_only, _ = _run_workflow_script(
        CLARITY_SCRIPT,
        {"report": [str(si_tex)]},
        lambda *a, **kw: None,
        monkeypatch,
        cwd=tmp_path,
    )
    assert out_si_only["passes_run"] == ["clarity_si_auditor"]
    assert out_si_only["raw_subagent_gate"]["overall_verdict"] == "AUDIT_INCOMPLETE"
    assert out_si_only["raw_subagent_gate"]["failed_passes"] == ["clarity_si_auditor"]
    assert out_si_only["raw_subagent_gate"]["ready_before_main_verification"] is False

    # 3. Recheck mode: unresolved prior + huge diff truncation warning
    huge_diff = tmp_path / "big.diff"
    huge_diff.write_text("+" + ("x" * 30000), encoding="utf-8")

    def _recheck_agent(prompt, schema, role, type_name, model):
        pid = "clarity_main_auditor" if "clarity_main_auditor" in prompt else "clarity_si_auditor"
        return {
            "pass_id": pid,
            "pass_role": role,
            "summary": "Partial fix.",
            "clarity_verdict": "PASS_CLEAN",
            "remaining_highest_priority_count": 0,
            "prior_issue_assessments": [
                {
                    "prior_item": "Item 1",
                    "status": "partially_addressed" if pid == "clarity_main_auditor" else "addressed",
                    "evidence_from_revision": "Partial wording update.",
                    "remaining_action": "Clarify denominator.",
                }
            ],
            "new_regressions": [],
        }

    out_recheck, _ = _run_workflow_script(
        CLARITY_SCRIPT,
        {
            "mode": "recheck",
            "report": [str(main_tex), str(si_tex)],
            "previous_review": "Prior clarity review text.",
            "diff_file": str(huge_diff),
        },
        _recheck_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    rg = out_recheck["raw_subagent_gate"]
    assert rg["overall_verdict"] == "REVISION_REQUIRED"
    assert rg["unresolved_prior_count"] == 1
    assert rg["ready_before_main_verification"] is False
    assert any("truncated" in w.lower() for w in rg["diff_warnings"])


def test_stage2_opt_in_clarity_auditors_routing_and_gate(tmp_path, monkeypatch):
    """Verify Option B Stage 2 opt-in wiring for clarity_main_auditor + clarity_si_auditor side-by-side with student_reviewer."""
    _write_lab_overlay(tmp_path)
    main_tex = tmp_path / "manuscript.tex"
    si_tex = tmp_path / "SI1.tex"
    main_pdf = tmp_path / "manuscript.pdf"
    si_pdf = tmp_path / "supplements.pdf"
    refs_bib = tmp_path / "refs.bib"
    main_tex.write_text(
        "\\section{Introduction}\nWe propose an estimator \\cite{ref1} with `bad_quotes`.\n",
        encoding="utf-8",
    )
    si_tex.write_text("\\section{S1}\nExtended derivation.\n", encoding="utf-8")
    main_pdf.write_bytes(b"%PDF-1.4\n")
    si_pdf.write_bytes(b"%PDF-1.4\n")
    refs_bib.write_text("@article{ref1, title={Baseline Method}}\n", encoding="utf-8")

    captured = {}

    def _stage2_opt_in_agent(prompt, schema, role, type_name, model):
        if "reviewer_id='clarity_main_auditor'" in prompt:
            captured["clarity_main"] = (prompt, schema)
            return {
                "reviewer_id": "clarity_main_auditor",
                "reviewer_role": role,
                "summary": "One Fix item.",
                "clarity_verdict": "REVISION_REQUIRED",
                "highest_priority_count": 0,
                "findings": [
                    {
                        "priority": "standard",
                        "action_tag": "Fix",
                        "lens": "claim_scope_and_adverse_symmetry",
                        "section_group": "results_and_claims",
                        "location": "Sec. 3",
                        "verbatim_quote": "always outperforms",
                        "diagnosis": "Adverse case omitted from headline.",
                        "concrete_edit_or_author_check": "Qualify regime boundary.",
                    }
                ],
            }
        if "reviewer_id='clarity_si_auditor'" in prompt:
            captured["clarity_si"] = (prompt, schema)
            return {
                "reviewer_id": "clarity_si_auditor",
                "reviewer_role": role,
                "summary": "One advisory clarity suggestion.",
                "clarity_verdict": "MINOR_CLARITY_POLISH",
                "highest_priority_count": 0,
                "findings": [
                    {
                        "priority": "standard",
                        "action_tag": "Clarity",
                        "lens": "layout_and_table_readability",
                        "section_group": "si_specific_consistency",
                        "location": "SI Table S1",
                        "verbatim_quote": "Table S1 header",
                        "diagnosis": "Header units could be clearer.",
                        "concrete_edit_or_author_check": "Add units to column header.",
                    }
                ],
            }
        captured["student"] = (prompt, schema)
        return {
            "reviewer_id": "student_reviewer",
            "reviewer_role": role,
            "domain_verdict": "ready_to_share",
            "p0_p1_count": 0,
            "summary": "Self-contained.",
            "self_containment_summary": "OK.",
            "forward_reference_violations": [],
            "undefined_or_ambiguous_symbols": [],
            "derivation_breaks": [],
            "findings": [],
        }

    out, _ = _run_workflow_script(
        REVIEW_SCRIPT,
        {
            "stage": "stage2a",
            "reviewers": ["clarity_main_auditor", "clarity_si_auditor", "student_reviewer"],
            "student_sequential": False,
            "report": [str(main_tex), str(si_tex)],
            "reader_report": [str(main_pdf), str(si_pdf)],
            "extra_files": [str(refs_bib)],
        },
        _stage2_opt_in_agent,
        monkeypatch,
        cwd=tmp_path,
    )
    assert out["reviewers_run"] == ["student_reviewer", "clarity_main_auditor", "clarity_si_auditor"]

    # Both clarity auditors receive Main/SI .tex + compiled PDFs + .bib, while withholding preflight_lint & local_overlay
    for key in ("clarity_main", "clarity_si"):
        p_txt, sch = captured[key]
        assert "manuscript.tex" in p_txt and "SI1.tex" in p_txt
        assert "manuscript.pdf" in p_txt and "supplements.pdf" in p_txt
        assert "refs.bib" in p_txt
        assert "Quantum lab sentinel" not in p_txt
        assert "0-TOKEN PRE-FLIGHT" not in p_txt
        assert "clarity_verdict" in sch["properties"]

    # Gate counts ONLY the blocking `Fix` item (1), NOT the advisory `standard`+`Clarity` item
    sg = out["stage_gate"]
    assert sg["total_p0_p1_count"] == 1
    assert sg["ready_to_advance"] is False
    assert "clarity_main_auditor:REVISION_REQUIRED" in sg["blocking_reasons"]

    # export_panel.py gate mirrors blocking vs. advisory behavior
    spec = importlib.util.spec_from_file_location("export_panel_clarity", str(SUITE_ROOT / "scripts" / "export_panel.py"))
    ep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ep)
    g_adv = ep.evaluate_gate(
        "stage2a",
        [
            {
                "reviewer_id": "clarity_main_auditor",
                "clarity_verdict": "MINOR_CLARITY_POLISH",
                "highest_priority_count": 0,
                "findings": [{"priority": "standard", "action_tag": "Clarity"}],
            }
        ],
    )
    assert g_adv["ready_to_advance"] is True and g_adv["total_p0_p1_count"] == 0

    g_blk = ep.evaluate_gate(
        "stage2a",
        [
            {
                "reviewer_id": "clarity_si_auditor",
                "clarity_verdict": "MINOR_CLARITY_POLISH",
                "highest_priority_count": 0,
                "findings": [{"priority": "standard", "action_tag": "Author check"}],
            }
        ],
    )
    assert g_blk["ready_to_advance"] is False and g_blk["total_p0_p1_count"] == 1


def test_storyflow_number_tag_detectors_and_readability_tunings(tmp_path):
    """Verify 0-token number-density/tag-burst detectors and surgical readability prompt tunings."""
    spec = importlib.util.spec_from_file_location(
        "preflight_lint_readability",
        str(SUITE_ROOT / "scientific-report-review" / "scripts" / "preflight_lint.py"),
    )
    pl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pl)

    tex = tmp_path / "draft.tex"
    tex.write_text(
        "\\begin{document}\n"
        "\\section{Results}\n"
        # Clean paragraph: lots of citations/refs/subscripts and em-dashes, should NOT trigger either detector
        "As shown in Section~2, Table~1, Figure~3, and Eq.~4\\cite{a2024,b2025}, the $\\alpha$-good scheme---unlike "
        "earlier work---reduced cost by 1.8$\\times$ on H$_2$O while keeping error below 0.5\\%.\n\n"
        # Number-density spike (>=12 numeric values in one paragraph)
        "Across benchmarks, ratios were 1.12$\\times$, 1.45$\\times$, 2.03$\\times$, 2.61$\\times$, 3.04$\\times$, "
        "0.97$\\times$, 1.29$\\times$, 2.00$\\times$, 1.99$\\times$, 10.60$\\times$, 1.34$\\times$, and 1.35$\\times$ "
        "at $10^{9}$ samples.\n\n"
        # Tag-burst sentence (>=5 distinct method/acronym tags in one sentence)
        "We compare \\textbf{ALPHA-OPT} against \\textbf{BETA-SE}, \\textbf{GAMMA-FULL}, \\mbox{-ALT}, "
        "\\mbox{-FW}, and \\mbox{+prior} under identical settings.\n"
        "\\end{document}\n",
        encoding="utf-8",
    )

    rep = pl.run_preflight_lint([str(tex)], base_dir=tmp_path)
    story = rep["storyflow"]
    num_hits = story.get("number_density_spikes", [])
    tag_hits = story.get("tag_burst_sentences", [])
    assert len(num_hits) == 1 and "L5:" in num_hits[0]
    assert len(tag_hits) == 1 and "L7:" in tag_hits[0]
    assert "ALPHA-OPT" in tag_hits[0] and "+prior" in tag_hits[0]

    # Verify reviewer routing: structure_narrative gets both; conciseness_editor gets number_density_spikes; average_reader gets none
    sn_txt = pl.format_lint_for_reviewer(rep, "structure_narrative")
    ce_txt = pl.format_lint_for_reviewer(rep, "conciseness_editor")
    ar_txt = pl.format_lint_for_reviewer(rep, "average_reader")
    assert "Numeric-ratio density spikes" in sn_txt
    assert "Method/acronym tag-burst sentences" in sn_txt
    assert "Numeric-ratio density spikes" in ce_txt
    assert ar_txt == ""

    # Verify surgical prompt/guide tunings are present across synced skill files
    clarity_md = (SUITE_ROOT / "manuscript-clarity-audit" / "SKILL.md").read_text(encoding="utf-8")
    clarity_py = CLARITY_SCRIPT.read_text(encoding="utf-8")
    guide_md = (SUITE_ROOT / "scientific-report-review" / "references" / "supervisor-writing-guide.md").read_text(encoding="utf-8")
    panel_py = REVIEW_SCRIPT.read_text(encoding="utf-8")
    for text in (clarity_md, clarity_py):
        assert "endpoint-only" in text.lower()
        assert "named comparison/ablation series" in text.lower()
    assert "Precondition before comparison" in guide_md
    assert "number_density_spikes" in panel_py and "tag_burst_sentences" in panel_py
    assert "illustrative figures/diagrams depicting symbols or weights before their defining equation" in panel_py


def _load_script_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, str(SUITE_ROOT / rel_path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_export_panel_clarity_screen_ledger_and_manifest_completeness(tmp_path):
    """Verify export_panel.py supports clarity/screen workflows, Stage 1A->1B ledger extraction, and manifest completeness."""
    ep = _load_script_module("export_panel_compat", "scripts/export_panel.py")

    main_tex = tmp_path / "main.tex"
    si_tex = tmp_path / "si.tex"
    bib = tmp_path / "refs.bib"
    main_tex.write_text("\\section{Intro}\nText.\n", encoding="utf-8")
    si_tex.write_text("\\section{SI}\nProof.\n", encoding="utf-8")
    bib.write_text("@article{k2024, title={T}, author={A}, year={2024}}\n", encoding="utf-8")

    # 1. Clarity workflow export + fail-closed gate (pass, advisory, blocking, missing pass)
    clarity_out = tmp_path / "clarity_prompts"
    manifest = ep.export_prompts(
        "clarity",
        {"main_files": [str(main_tex)], "si_files": [str(si_tex)], "bib_files": [str(bib)]},
        clarity_out,
    )
    assert manifest["workflow"] == "clarity"
    assert [a["id"] for a in manifest["agents"]] == ["clarity_main_auditor", "clarity_si_auditor"]
    assert all(a["requires_vision"] is False for a in manifest["agents"])
    # Adding a compiled PDF triggers requires_vision=True on clarity passes
    main_pdf = tmp_path / "main.pdf"
    main_pdf.write_bytes(b"%PDF-1.4\n")
    manifest_pdf = ep.export_prompts(
        "clarity",
        {"main_files": [str(main_tex), str(main_pdf)], "si_files": [str(si_tex)]},
        tmp_path / "clarity_pdf_prompts",
    )
    assert all(a["requires_vision"] is True for a in manifest_pdf["agents"])

    # Missing SI pass must fail closed via manifest completeness check
    g_missing = ep.evaluate_clarity_gate(
        [{"pass_id": "clarity_main_auditor", "verdict": "PASS_CLEAN", "highest_priority_count": 0, "findings": []}],
        manifest=manifest,
    )
    assert g_missing["overall_verdict"] == "AUDIT_INCOMPLETE"
    assert g_missing["ready_to_advance"] is False
    assert "clarity_si_auditor" in g_missing["failed_passes"]

    # Both passes present: standard Clarity item is advisory (passes); standard Author check is blocking
    g_adv = ep.evaluate_clarity_gate(
        [
            {
                "pass_id": "clarity_main_auditor",
                "verdict": "MINOR_CLARITY_POLISH",
                "highest_priority_count": 0,
                "findings": [{"priority": "standard", "action_tag": "Clarity"}],
            },
            {
                "pass_id": "clarity_si_auditor",
                "verdict": "PASS_CLEAN",
                "highest_priority_count": 0,
                "findings": [],
            },
        ],
        manifest=manifest,
    )
    assert g_adv["overall_verdict"] == "MINOR_CLARITY_POLISH"
    assert g_adv["ready_to_advance"] is True

    g_blk = ep.evaluate_clarity_gate(
        [
            {
                "pass_id": "clarity_main_auditor",
                "verdict": "MINOR_CLARITY_POLISH",
                "highest_priority_count": 0,
                "findings": [{"priority": "standard", "action_tag": "Author check"}],
            },
            {
                "pass_id": "clarity_si_auditor",
                "verdict": "PASS_CLEAN",
                "highest_priority_count": 0,
                "findings": [],
            },
        ],
        manifest=manifest,
    )
    assert g_blk["overall_verdict"] == "REVISION_REQUIRED"
    assert g_blk["ready_to_advance"] is False

    # 2. Stage 1A -> Stage 1B ledger extraction and manifest completeness for review
    s1a_dir = tmp_path / "s1a_results"
    s1a_dir.mkdir()
    (s1a_dir / "03_savings_origin_auditor.json").write_text(
        json.dumps(
            {
                "reviewer_id": "savings_origin_auditor",
                "overall_ledger_verdict": "SURVIVES_WITH_DISCLOSED_TRADEOFF",
                "p0_count": 0,
                "p0_p1_count": 0,
                "summary": "1.6x net structural gain survives after accounting for precomputation.",
                "savings_origin_ledger": [
                    {
                        "claim": "2.4x fewer shots via variance reduction",
                        "residual_survival": "MODEST_BUT_REAL",
                        "disclosed_and_scoped": True,
                        "origin_buckets": {
                            "bucket2_compromise_class": "none",
                            "bucket3_ledger_class": "C1_offline_precompute",
                        },
                        "paid_or_compromised_budget": "1.6x true structural gain after offline setup",
                    }
                ],
                "findings": [],
            }
        ),
        encoding="utf-8",
    )
    ledger_txt = ep.extract_stage1a_ledger(str(s1a_dir))
    assert "SURVIVES_WITH_DISCLOSED_TRADEOFF" in ledger_txt
    assert "MODEST_BUT_REAL" in ledger_txt and "1.6x true structural gain" in ledger_txt

    s1b_out = tmp_path / "s1b_prompts"
    m_1b = ep.export_prompts(
        "review",
        {"stage": "stage1b", "report": [str(main_tex)], "stage1a_ledger": ledger_txt},
        s1b_out,
    )
    assert [a["id"] for a in m_1b["agents"]] == ["novelty_strategist"]
    assert m_1b["agents"][0]["requires_web_search"] is True
    p_1b = (s1b_out / m_1b["agents"][0]["prompt_file"]).read_text(encoding="utf-8")
    assert "1.6x true structural gain" in p_1b

    # Stage 1A manifest completeness blocks when 2 of 3 trio reviewers are missing
    m_1a = ep.export_prompts("review", {"stage": "stage1a", "report": [str(main_tex)]}, tmp_path / "s1a_prompts")
    g_1a_incomplete = ep.evaluate_gate(
        "stage1a",
        [{"reviewer_id": "savings_origin_auditor", "verdict": "PASS", "p0_p1_count": 0, "findings": []}],
        manifest=m_1a,
    )
    assert g_1a_incomplete["ready_to_advance"] is False
    assert any("AUDIT_INCOMPLETE" in r for r in g_1a_incomplete["blocking_reasons"])

    # 3. Idea-novelty-screen fail-closed gate on blocked_or_offline
    g_scr = ep.evaluate_screen_gate(
        [
            {"scout_id": "theory_killer", "fatal_blocker_count": 0},
            {"scout_id": "baseline_floor_scout", "fatal_blocker_count": 0},
            {
                "scout_id": "literature_novelty_strategist",
                "fatal_blocker_count": 0,
                "novelty_verdict": "CLEAR_DIFFERENTIATOR",
                "live_search_status": "blocked_or_offline",
            },
        ],
        track="numerical_algorithm",
    )
    assert g_scr["recommendation"] == "NEEDS_LIVE_SEARCH_VERIFICATION"
    assert g_scr["ready_to_advance"] is False


def test_run_openai_compat_deepseek_kimi_guards_retries_and_web_search(tmp_path):
    """Verify zero-dep OpenAI-compatible runner handles DeepSeek <think>, retries, fail-closed guards, and Kimi $web_search."""
    ep = _load_script_module("export_panel_runner", "scripts/export_panel.py")
    runner = _load_script_module("run_openai_compat_test", "scripts/run_openai_compat.py")

    # 1. <think> + code-fence stripping
    raw = '<think>Let me analyze this carefully.\n{"fake": true}</think>\n```json\n{"a": 1, "b": "ok"}\n```'
    assert runner.extract_json_object(raw) == {"a": 1, "b": "ok"}

    # 2. Inline context collection with truncation warning
    src_py = tmp_path / "solver.py"
    src_py.write_text("x = 1\n" * 50, encoding="utf-8")
    report_tex = tmp_path / "paper.tex"
    report_tex.write_text("\\section{Method}\nEquation $y = Ax$.\n", encoding="utf-8")
    ctx, warns = runner.collect_inline_context(
        {"report": [str(report_tex)], "extra_files": [str(src_py)]},
        base_dir=tmp_path,
        max_file_chars=60,
        max_total_chars=500,
    )
    assert "paper.tex" in ctx and "solver.py" in ctx
    assert any("truncated" in w.lower() for w in warns)

    # 3. Stage 0 DeepSeek run: schema retry with strict user/assistant/user alternation + fail-closed execution_status guard
    s0_prompts = tmp_path / "s0_prompts"
    ep.export_prompts("review", {"stage": "stage0", "report": [str(report_tex)], "extra_files": [str(src_py)]}, s0_prompts)

    seen_payloads = []

    def stub_deepseek_stage0(endpoint, api_key, payload, timeout=300):
        seen_payloads.append(json.loads(json.dumps(payload)))
        if len(seen_payloads) == 1:
            # First call omits required keys -> triggers corrective retry
            return {"choices": [{"finish_reason": "stop", "message": {"content": "<think>hmm</think>{\"reviewer_id\": \"code_math_auditor\"}"}}]}
        # Second call returns valid schema, but tries to claim `executed_passed` without a shell!
        valid = {
            "reviewer_id": "code_math_auditor",
            "reviewer_role": "Code-to-Math Alignment Auditor",
            "summary": "Equations align with solver.",
            "findings": [],
            "stage0_verdict": "ALIGNED_FAIL_LOUD",
            "p0_p1_count": 0,
            "stage0_closed": True,
            "execution_status": "executed_passed",
            "execution_summary": "claimed pytest pass",
        }
        return {"choices": [{"finish_reason": "stop", "message": {"content": f"<think>done</think>\n{json.dumps(valid)}"}}]}

    ds_cfg = runner._resolve_provider("deepseek", "", "", "", dry_run=True)
    ds_cfg["api_key"] = "test-key"
    s0_results = tmp_path / "s0_results"
    summary_s0 = runner.execute_manifest(
        s0_prompts / "manifest.json",
        s0_results,
        ds_cfg,
        base_dir=tmp_path,
        retries=2,
        http_fn=stub_deepseek_stage0,
    )
    # deepseek-reasoner must omit temperature
    assert "temperature" not in seen_payloads[0]
    # Retry call must strictly alternate roles: system, user, assistant, user
    assert [m["role"] for m in seen_payloads[1]["messages"]] == ["system", "user", "assistant", "user"]
    # Post-guard must force execution_status -> blocked_by_permission and Stage 0 gate must fail closed
    saved_s0 = json.loads((s0_results / "01_code_math_auditor.json").read_text(encoding="utf-8"))
    assert saved_s0["execution_status"] == "blocked_by_permission"
    assert summary_s0["gate"]["ready_to_advance"] is False
    assert (s0_results / "gate_result.json").is_file() and (s0_results / "run_summary.json").is_file()

    # 4. Stage 1B Kimi run:
    # (a) Offline without prior_art_summary -> post-guard forces blocked_or_offline -> gate blocks
    s1b_prompts = tmp_path / "s1b_prompts"
    ep.export_prompts("review", {"stage": "stage1b", "report": [str(report_tex)]}, s1b_prompts)

    def stub_offline_1b(endpoint, api_key, payload, timeout=300):
        resp = {
            "reviewer_id": "novelty_strategist",
            "reviewer_role": "Novelty & Literature Strategist",
            "summary": "Looks novel.",
            "findings": [],
            "live_search_status": "searched_live",
            "novelty_assessment": {
                "novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR",
                "target_venue_bar_analysis": "Meets bar.",
                "irreducible_new_idea": "Core estimator.",
                "contributions": [],
            },
        }
        return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(resp)}}]}

    kimi_cfg = runner._resolve_provider("kimi", "", "", "", dry_run=True)
    kimi_cfg["api_key"] = "test-key"
    s1b_off_res = tmp_path / "s1b_off_res"
    sum_off = runner.execute_manifest(
        s1b_prompts / "manifest.json",
        s1b_off_res,
        kimi_cfg,
        base_dir=tmp_path,
        enable_kimi_web_search=False,
        http_fn=stub_offline_1b,
    )
    saved_off = json.loads((s1b_off_res / "01_novelty_strategist.json").read_text(encoding="utf-8"))
    assert saved_off["live_search_status"] == "blocked_or_offline"
    assert sum_off["gate"]["ready_to_advance"] is False

    # (b) With --enable-kimi-web-search -> handles multi-turn $web_search tool_calls echo and preserves searched_live
    kimi_calls = []

    def stub_kimi_web(endpoint, api_key, payload, timeout=300):
        kimi_calls.append(json.loads(json.dumps(payload)))
        if len(kimi_calls) == 1:
            assert payload["tools"][0]["function"]["name"] == "$web_search"
            return {
                "choices": [
                    {
                        "finish_reason": "tool_calls",
                        "message": {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "call_ws_1",
                                    "type": "function",
                                    "function": {"name": "$web_search", "arguments": "{\"search_result\": {\"query\": \"test\"}}"},
                                }
                            ],
                        },
                    }
                ]
            }
        # Second turn must echo the tool result back
        assert kimi_calls[1]["messages"][-1]["role"] == "tool"
        assert kimi_calls[1]["messages"][-1]["tool_call_id"] == "call_ws_1"
        resp = {
            "reviewer_id": "novelty_strategist",
            "reviewer_role": "Novelty & Literature Strategist",
            "summary": "Verified via live search.",
            "findings": [],
            "live_search_status": "searched_live",
            "novelty_assessment": {
                "novelty_verdict": "CLEAR_NOVELTY_ABOVE_BAR",
                "target_venue_bar_analysis": "Meets bar.",
                "irreducible_new_idea": "Core estimator.",
                "contributions": [],
            },
        }
        return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(resp)}}]}

    s1b_web_res = tmp_path / "s1b_web_res"
    sum_web = runner.execute_manifest(
        s1b_prompts / "manifest.json",
        s1b_web_res,
        kimi_cfg,
        base_dir=tmp_path,
        enable_kimi_web_search=True,
        http_fn=stub_kimi_web,
    )
    saved_web = json.loads((s1b_web_res / "01_novelty_strategist.json").read_text(encoding="utf-8"))
    assert saved_web["live_search_status"] == "searched_live"
    assert sum_web["gate"]["ready_to_advance"] is True
    assert len(kimi_calls) == 2

    # 5. Dry-run executes with zero HTTP calls and zero API keys
    sum_dry = runner.execute_manifest(
        s1b_prompts / "manifest.json",
        tmp_path / "dry_res",
        kimi_cfg,
        base_dir=tmp_path,
        dry_run=True,
        http_fn=lambda *a, **k: (_ for _ in ()).throw(AssertionError("HTTP should not be called in dry_run")),
    )
    assert sum_dry["dry_run"] is True and sum_dry["agent_runs"][0]["status"] == "dry_run"


def test_manage_skills_install_copies_helper_scripts_and_preserves_overlays(tmp_path):
    """Verify manage_skills.py installs all 7 skills + helper scripts and preserves local_config.yaml."""
    import types

    ms = _load_script_module("manage_skills_test", "scripts/manage_skills.py")

    target_root = tmp_path / "installed_skills"
    target_root.mkdir(parents=True)
    # Pre-seed user overlays at target root (must be preserved across install/update)
    (target_root / "local_config.yaml").write_text("domain: custom_test_domain\n", encoding="utf-8")
    (target_root / "local_overlay.md").write_text("# Private overlay\n", encoding="utf-8")

    rc = ms.cmd_install(types.SimpleNamespace(target=str(target_root)))
    assert rc == 0

    for skill in ms.PUBLIC_SKILL_DIRS:
        assert (target_root / skill / "SKILL.md").is_file()
    assert (target_root / "scripts" / "export_panel.py").is_file()
    assert (target_root / "scripts" / "run_openai_compat.py").is_file()
    assert (target_root / "local_config.yaml").read_text(encoding="utf-8") == "domain: custom_test_domain\n"
    assert (target_root / "local_overlay.md").read_text(encoding="utf-8") == "# Private overlay\n"


