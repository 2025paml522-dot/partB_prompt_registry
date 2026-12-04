"""End-to-end demo: raw QA note -> normaliser -> classifier -> disposition validator -> RCA writer (4 registry prompts).

  python pipeline.py --model qwen3:8b --row 18
Uses one row of data/issue_catalogue.csv: the tester's note is rebuilt from the summary (or pass --note), the
Team Leader's disposition/history and the engineer's notes come from the catalogue (in production they come
from the defect tracker).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from data.build_golden import history, platform  # noqa: E402
from eval.llm_client import OllamaChat, run_prompt  # noqa: E402
from registry.registry import PromptRegistry  # noqa: E402


def run(model: str, row: dict, note: str, models: dict | None = None) -> dict:
    """models: optional per-prompt model assignment (Task B5 option b), e.g. {"issue_normaliser": "qwen3:8b"}"""
    reg, client, trace = PromptRegistry(), OllamaChat(), {}
    pick = lambda pid: (models or {}).get(pid, model)  # noqa: E731

    def step(pid, data):
        rec = run_prompt(client, reg.get(pid, "production", pick(pid)), data)
        trace[pid] = {k: rec[k] for k in ("first_pass_valid", "valid_after_repair", "repair_method", "latency_s",
                                          "input_tokens", "output_tokens", "errors_final")}
        if not rec["output"]:
            raise SystemExit(f"{pid} failed: {rec['errors_final']}")
        print(f"\n### {pid} ({pick(pid)}) {rec['latency_s']:.1f}s\n{json.dumps(rec['output'], indent=2)}")
        return rec["output"]

    issue = step("issue_normaliser", {"issue_ref": row["issue_ref"], "source_doc": row["source"], "raw_text": note})
    tri = step("issue_classifier", {"issue": issue, "environment": "uat_qa"})
    val = step("disposition_validator", {
        "issue_ref": issue["issue_ref"], "summary": issue["summary"], "module": issue["module"],
        "issue_type": issue["issue_type"], "priority": tri["priority"], "assigned_team": tri["assigned_team"],
        "disposition": row["disposition"], "status_history": history(row), "reopened": row["reopened"] == "Y",
        "duplicate_of": None, "tl_note": row["tl_note"] or None, "resolution_note": row["root_cause"] or None})
    out = {"issue": issue, "triage": tri, "disposition": val, "trace": trace}
    if val["rca_status"] == "required":
        out["rca"] = step("rca_writer", {
            "issue_ref": issue["issue_ref"], "summary": issue["summary"], "platform": platform(row), "module": issue["module"],
            "priority": tri["priority"], "environment": "uat_qa", "reopened": row["reopened"] == "Y",
            "resolver_team": tri["resolver_team"],
            "notes": {"root_cause_category": row["root_cause_category"], "root_cause": row["root_cause"],
                      "fix_done": row["fix_done"], "preventive_action": row["preventive_action"],
                      "retest_result": row["retest_result"]}})
    else:
        print(f"\nNo RCA: rca_status = {val['rca_status']}, next action = {val['next_action']}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3:8b")
    ap.add_argument("--row", type=int, default=26, help="row number in data/issue_catalogue.csv")
    ap.add_argument("--note", default=None, help="raw tester note (default: the catalogue summary)")
    a = ap.parse_args()
    rows = {int(r["row"]): r for r in csv.DictReader(open(ROOT / "data" / "issue_catalogue.csv", encoding="utf-8"))}
    r = rows[a.row]
    out = run(a.model, r, a.note or r["summary"])
    (ROOT / "eval" / "results").mkdir(parents=True, exist_ok=True)
    (ROOT / "eval" / "results" / "pipeline_demo.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("\ntrace:", json.dumps(out["trace"], indent=2))
