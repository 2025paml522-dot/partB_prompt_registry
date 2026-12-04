"""Offline tests: python -m pytest -q tests   (no Ollama needed)"""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.llm_client import MockChat, repair_json, run_prompt  # noqa: E402
from registry.registry import PromptRegistry  # noqa: E402
from schemas.disposition import DispositionReport  # noqa: E402
from schemas.normalise import NormalisedIssue  # noqa: E402
from schemas.rca import RCAReport  # noqa: E402
from schemas.triage import Triage  # noqa: E402

reg = PromptRegistry()
TRI = dict(issue_ref="RPM-034", module="alerts", issue_type="data_integrity", priority="P2", assigned_team="Junior Developer",
           resolver_team="Backend", resolution_sla_hours=48, clinical_safety_flag=True, confidence=0.9,
           rationale="Resolved alert still shown on resident page; clinical override applies.")


def test_registry_has_4_prompts_and_2_versions():
    assert reg.ids() == ["disposition_validator", "issue_classifier", "issue_normaliser", "rca_writer"]
    assert any(len(v) >= 2 for v in reg.entries.values())


def test_get_resolves_versions_and_variants():
    assert reg.get("issue_classifier", "production").entry.version == "1.1.0"
    assert reg.get("issue_classifier", "1.0.0").entry.version == "1.0.0"
    p = reg.get("issue_classifier", model="deepseek-r1:14b")      # family fallback
    assert p.params["strip_think_tags"] is True and p.params["temperature"] == 0.0


def test_few_shots_are_schema_valid():
    for pid, vs in reg.entries.items():
        for v, e in vs.items():
            p = reg.get(pid, v)
            for fs in e.few_shots:
                p.input_model.model_validate(fs.input)
                p.output_model.model_validate(fs.output)


def test_triage_valid_case():
    Triage(**TRI)


def test_br_t1_assignee_by_priority():
    with pytest.raises(ValidationError, match="BR-T1"):
        Triage(**{**TRI, "assigned_team": "UI/UX team"})


def test_br_t2_sla_by_priority():
    with pytest.raises(ValidationError, match="BR-T2"):
        Triage(**{**TRI, "resolution_sla_hours": 120})


def test_br_t3_clinical_override():
    with pytest.raises(ValidationError, match="BR-T3"):
        Triage(**{**TRI, "priority": "P3", "assigned_team": "Backend team", "resolution_sla_hours": 120})


def test_br_n1_question_is_not_defect():
    with pytest.raises(ValidationError, match="BR-N1"):
        NormalisedIssue(issue_ref="RPM-032", platform="web", role_area="Client Admin", module="alerts",
                        issue_type="question", summary="How is an Alert High raised?", is_defect=True,
                        multiple_issues=False, missing_information=[])


def test_br_d1_rca_rule_reopened_p3():
    base = dict(issue_ref="RPM-014", priority="P3", disposition="fixed", reopened=True, next_action="write_rca",
                resolution_sla_hours=120, violations=[], reporter_message="Fixed after a second attempt; RCA follows.")
    DispositionReport(**base, rca_status="required")
    with pytest.raises(ValidationError, match="BR-D1"):
        DispositionReport(**base, rca_status="not_required")


def test_br_r3_masking_required():
    fs = reg.get("rca_writer").entry.few_shots[0].output
    bad = json.loads(json.dumps(fs))
    bad["data_masking_confirmed"] = False
    with pytest.raises(ValidationError, match="BR-R3"):
        RCAReport.model_validate(bad)


def test_input_validation_rejects_bad_ref():
    with pytest.raises(ValidationError):
        reg.get("issue_normaliser").render({"issue_ref": "123", "source_doc": "x log", "raw_text": "something broke"})


def test_repair_ladder_counts_separately():
    p = reg.get("issue_classifier", model="qwen3:8b")
    fs = p.entry.few_shots[0]
    rec = run_prompt(MockChat(fs.output, break_first=True), p, fs.input)
    assert rec["first_pass_valid"] is False and rec["valid_after_repair"] is True and rec["repair_method"] == "json_repair"
    assert run_prompt(MockChat(fs.output), p, fs.input)["first_pass_valid"] is True


def test_repair_json():
    assert json.loads(repair_json('<think>x</think>```json\n{"a": None,}```')) == {"a": None}


def test_render_contains_rules_and_schema():
    p = reg.get("disposition_validator")
    m = p.render(p.entry.few_shots[0].input)
    assert "Disposition rules" in m[0]["content"] and "rca_status" in m[1]["content"]


def test_golden_set_valid():
    out = subprocess.run([sys.executable, str(ROOT / "eval" / "evaluate.py"), "--validate-golden"], capture_output=True, text=True)
    assert "GOLDEN SET VALID" in out.stdout, out.stdout + out.stderr


def test_token_count_runs():
    out = subprocess.run([sys.executable, str(ROOT / "token_count.py"), "--method", "approx"], capture_output=True, text=True)
    assert "Registry total" in out.stdout, out.stderr
