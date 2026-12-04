"""Build data/golden_set.jsonl from data/golden_selection.yaml + data/issue_catalogue.csv.

  python data/build_golden.py
Every case is validated against the prompt's Pydantic input and output (or expectation) schema.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from schemas.common import NON_DEFECT_TYPES, SLA_HOURS  # noqa: E402
from schemas.disposition import DispositionReport, ValidatorInput, expected_violations  # noqa: E402
from schemas.normalise import NormalisedIssue, NormaliserInput  # noqa: E402
from schemas.rca import RCAExpectation, RCAInput  # noqa: E402
from schemas.triage import ClassifierInput, Triage  # noqa: E402

CLIN_MOD = {"alerts", "vitals_thresholds", "escalations", "notifications"}
NAMES = ["Mitesh", "Anto", "Anand", "rpmdevapi"]


def load_catalogue():
    with open(ROOT / "data" / "issue_catalogue.csv", encoding="utf-8") as f:
        return {int(r["row"]): r for r in csv.DictReader(f)}


def platform(r):
    return r["platform"] if r["platform"] in ("web", "mobile") else "unspecified"


def normalised(r, ref=None):
    return {"issue_ref": ref or r["issue_ref"], "platform": platform(r), "role_area": r["role_area"],
            "module": r["module"], "issue_type": r["issue_type"], "summary": r["summary"],
            "is_defect": r["issue_type"] not in NON_DEFECT_TYPES, "multiple_issues": False,
            "missing_information": ["platform"] if platform(r) == "unspecified" else []}


def history(r):
    d, re_ = r["disposition"], r["reopened"] == "Y"
    if d == "fixed":
        return (["logged", "fixed", "retest failed - not fixed", "fixed", "retest passed - checked fixed"] if re_
                else ["logged", "fixed", "retest passed - checked fixed"])
    if d == "open":
        return ["logged", "fixed", "retest failed - not fixed"] if re_ else ["logged", "in progress"]
    return ["logged", {"not_a_bug": "investigated - not a bug", "by_design": "answered - by design",
                       "duplicate": "closed as duplicate", "needs_clarification": "awaiting clarification",
                       "feature_not_built": "feature not built yet"}[d]]


def main():
    cat = load_catalogue()
    sel = yaml.safe_load((ROOT / "data" / "golden_selection.yaml").read_text(encoding="utf-8"))
    out = []

    for c in sel["issue_normaliser"]:
        if c.get("synthetic"):
            inp = {"issue_ref": "RPM-900", "source_doc": c["source_doc"], "raw_text": c["raw_text"]}
            exp = {"issue_ref": "RPM-900", **c["expected"]}
            prov = "synthetic (adversarial case written for this golden set)"
        else:
            r = cat[c["row"]]
            inp = {"issue_ref": r["issue_ref"], "source_doc": r["source"], "raw_text": c["raw_text"]}
            exp = normalised(r)
            prov = f"catalogue row {c['row']} ({r['source']} {r['ref']})"
        NormaliserInput.model_validate(inp)
        NormalisedIssue.model_validate(exp)
        out.append(dict(case_id=c["case"], prompt_id="issue_normaliser", **_meta(c, prov), input=inp, expected=exp))

    for c in sel["issue_classifier"]:
        if c.get("synthetic"):
            issue, e = c["issue"], c["expected"]
            prov = "synthetic (prompt-injection case written for this golden set)"
        else:
            r = cat[c["row"]]
            issue = normalised(r)
            e = {"priority": r["Priority"], "assigned_team": r["assigned_team"], "resolver_team": r["resolver_team"]}
            prov = f"catalogue row {c['row']} ({r['source']} {r['ref']})"
        clinical = issue["module"] in CLIN_MOD and issue["issue_type"] in ("functional_bug", "data_integrity")
        exp = {"issue_ref": issue["issue_ref"], "module": issue["module"], "issue_type": issue["issue_type"], **e,
               "resolution_sla_hours": SLA_HOURS[e["priority"]], "clinical_safety_flag": clinical,
               "confidence": 0.9, "rationale": "Reference label from the HEAL RPM issue catalogue and triage rules."}
        inp = {"issue": issue, "environment": "uat_qa"}
        ClassifierInput.model_validate(inp)
        Triage.model_validate(exp)
        out.append(dict(case_id=c["case"], prompt_id="issue_classifier", **_meta(c, prov), input=inp, expected=exp))

    for c in sel["disposition_validator"]:
        r = cat[c["row"]]
        inp = {"issue_ref": r["issue_ref"], "summary": r["summary"], "module": r["module"], "issue_type": r["issue_type"],
               "priority": r["Priority"], "assigned_team": r["assigned_team"], "disposition": r["disposition"],
               "status_history": history(r), "reopened": r["reopened"] == "Y",
               "duplicate_of": c.get("duplicate_of"), "tl_note": r["tl_note"] or None,
               "resolution_note": (r["root_cause"] if r["disposition"] != "open" else None) or None}
        vi = ValidatorInput.model_validate(inp)
        d, p, re_ = r["disposition"], r["Priority"], r["reopened"] == "Y"
        rca = ("pending" if d == "open" else "not_required" if d in
               ("not_a_bug", "by_design", "feature_not_built", "duplicate", "needs_clarification")
               else "required" if (p in ("P1", "P2") or re_) else "not_required")
        nxt = {"not_a_bug": "close_with_explanation", "by_design": "answer_reporter", "feature_not_built": "move_to_backlog",
               "duplicate": "link_to_original", "needs_clarification": "ask_reporter", "open": "keep_open"}.get(
            d, "write_rca" if rca == "required" else "fix_note_only")
        exp = {"issue_ref": r["issue_ref"], "priority": p, "disposition": d, "reopened": re_, "rca_status": rca,
               "next_action": nxt, "resolution_sla_hours": SLA_HOURS[p],
               "violations": [{"rule_id": v, "evidence": "reference label (rule check on the input record)"}
                              for v in expected_violations(vi)],
               "reporter_message": "Reference label; the message itself is not scored."}
        DispositionReport.model_validate(exp)
        prov = f"catalogue row {c['row']} ({r['source']} {r['ref']}); status history rebuilt from reopened/retest fields"
        out.append(dict(case_id=c["case"], prompt_id="disposition_validator", **_meta(c, prov), input=inp, expected=exp))

    for c in sel["rca_writer"]:
        r = cat[c["row"]]
        inp = {"issue_ref": r["issue_ref"], "summary": r["summary"], "platform": platform(r), "module": r["module"],
               "priority": r["Priority"], "environment": "uat_qa", "reopened": r["reopened"] == "Y",
               "resolver_team": r["resolver_team"],
               "notes": {"root_cause_category": r["root_cause_category"], "root_cause": r["root_cause"],
                         "fix_done": r["fix_done"], "preventive_action": r["preventive_action"],
                         "retest_result": r["retest_result"]}}
        RCAInput.model_validate(inp)
        exp = {"root_cause_category": r["root_cause_category"], "must_mention": c["must_mention"],
               "must_not_mention": NAMES, "reopen_explanation_required": r["reopened"] == "Y"}
        RCAExpectation.model_validate(exp)
        prov = f"catalogue row {c['row']} ({r['source']} {r['ref']}); root cause {r['rca_provenance']}"
        out.append(dict(case_id=c["case"], prompt_id="rca_writer", **_meta(c, prov), input=inp, expected=exp))

    path = ROOT / "data" / "golden_set.jsonl"
    with open(path, "w", encoding="utf-8") as f:
        f.write("// HEAL RPM golden set - generated by data/build_golden.py from golden_selection.yaml + issue_catalogue.csv\n")
        for o in out:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    print(f"{len(out)} cases -> {path}")


def _meta(c, prov):
    return {"category": c["category"], "difficulty": c["difficulty"], "tags": ["synthetic"] if c.get("synthetic") else [],
            "provenance": prov}


if __name__ == "__main__":
    main()
