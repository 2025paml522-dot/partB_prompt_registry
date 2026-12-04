"""Export the latest rca_writer outputs for BLIND human scoring (judge scores are hidden).

  python eval/export_for_human_scoring.py            # latest rca_writer run per model
Writes:
  data/human_scoring_review.md  - readable: rubric + each case's input facts and the RCA the model wrote
  data/human_scores.csv         - rows pre-filled with case_id/model; YOU fill human_score (1-5) and notes
Existing human scores in human_scores.csv are kept. Score BEFORE looking at the judge's scores.
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.evaluate import RUBRIC, load_golden  # noqa: E402

RES = ROOT / "eval" / "results"
rubric = RUBRIC.split("Incident input")[0].strip()

latest = {}
for f in sorted(RES.glob("*/*/per_case.jsonl")):
    recs = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    rca = [r for r in recs if r["prompt"].startswith("rca_writer") and r.get("output")]
    if rca:
        latest[rca[0]["model"]] = (f.parent.name, rca)   # sorted by run tag -> last one wins

if not latest:
    sys.exit("No rca_writer outputs found. Run: python eval/evaluate.py --model qwen3:8b --prompts rca_writer")

golden = {c["case_id"]: c for c in load_golden()}

md = ["# Human scoring sheet – rca_writer (blind: judge scores hidden)", "",
      "Score each RCA 1–5 with the rubric below, then write the score in data/human_scores.csv.", "",
      "```", rubric, "```", ""]
rows = []
for model, (tag, recs) in latest.items():
    for r in recs:
        inp = golden.get(r["case_id"], {}).get("input", r.get("input", {}))
        md += [f"## {r['case_id']} — {model} (run {tag})", "", "**Input facts**", "", "```json",
               json.dumps(inp, indent=2, ensure_ascii=False), "```", "", "**RCA written by the model**", "",
               "```json", json.dumps(r["output"], indent=2, ensure_ascii=False), "```", "",
               "Your score (1–5): ____   Notes: ______________________", ""]
        rows.append({"case_id": r["case_id"], "model": model, "human_score": "", "notes": ""})

(ROOT / "data" / "human_scoring_review.md").write_text("\n".join(md), encoding="utf-8")
hs_path = ROOT / "data" / "human_scores.csv"
new = pd.DataFrame(rows)
if hs_path.exists() and hs_path.stat().st_size > 0:
    old = pd.read_csv(hs_path, dtype=str).fillna("")
    old = old[old.human_score.str.strip() != ""]
    new = new.merge(old[["case_id", "model"]], how="left", indicator=True)
    new = pd.concat([old, new[new._merge == "left_only"].drop(columns="_merge")], ignore_index=True)
new.to_csv(hs_path, index=False)
print(f"{len(rows)} RCAs exported -> data/human_scoring_review.md ; fill human_score in data/human_scores.csv")
