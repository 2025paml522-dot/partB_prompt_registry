"""Calibrate the LLM judge (RCA rubric) against human scores (brief constraint 16: >= 5 cases).

1. Run evaluate.py for rca_writer (judge scores land in per_case.jsonl).
2. Score at least 5 of those RCA outputs YOURSELF with the same 1-5 rubric (see RUBRIC in evaluate.py)
   in data/human_scores.csv:  case_id,model,human_score,notes
3. python eval/calibrate_judge.py
Reports exact agreement, within-1 agreement, MAE and Spearman rho; writes eval/results/judge_calibration.csv.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def main():
    hs = pd.read_csv(ROOT / "data" / "human_scores.csv")
    hs = hs[pd.to_numeric(hs.human_score, errors="coerce").notna()].copy()
    hs["human_score"] = hs.human_score.astype(int)
    if hs.empty:
        print("data/human_scores.csv has no scores yet.\n"
              "  1) python eval/export_for_human_scoring.py\n"
              "  2) read data/human_scoring_review.md and type a 1-5 score per row in data/human_scores.csv\n"
              "  3) python eval/calibrate_judge.py")
        return
    rows = []
    for f in (ROOT / "eval" / "results").glob("*/*/per_case.jsonl"):
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r.get("judge_score") is not None:
                rows.append({"case_id": r["case_id"], "model": r["model"], "judge_score": r["judge_score"],
                             "judge_reason": r.get("judge_reason", ""), "run": f.parent.name})
    js = pd.DataFrame(rows).sort_values("run").groupby(["case_id", "model"], as_index=False).tail(1)
    m = hs.merge(js, on=["case_id", "model"], how="inner")
    if len(m) < 5:
        print(f"only {len(m)} matched cases – score at least 5")
        if m.empty:
            return
    m["abs_err"] = (m.human_score - m.judge_score).abs()
    const = m.judge_score.nunique() < 2 or m.human_score.nunique() < 2
    out = {"n": len(m), "exact_agreement": round((m.abs_err == 0).mean(), 3), "within_1": round((m.abs_err <= 1).mean(), 3),
           "MAE": round(m.abs_err.mean(), 3),
           "spearman": round(m[["human_score", "judge_score"]].corr(method="spearman").iloc[0, 1], 3) if len(m) > 2 and not const else None,
           "judge_bias(mean judge - human)": round((m.judge_score - m.human_score).mean(), 3)}
    m.to_csv(ROOT / "eval" / "results" / "judge_calibration.csv", index=False)
    print(m[["case_id", "model", "human_score", "judge_score", "judge_reason"]].to_string(index=False))
    out = {k: (float(v) if v is not None and k != "n" else v) for k, v in out.items()}
    print(out)
    if const:
        print("note: Spearman undefined - judge (or human) gave the same score to every case. "
              "Report exact/within-1 agreement and bias instead; a constant judge cannot rank RCAs.")


if __name__ == "__main__":
    main()
