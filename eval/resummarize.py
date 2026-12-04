"""Rebuild eval/results/all_runs.csv from every per_case.jsonl with the current metrics (no model calls).

  python eval/resummarize.py
Use after updating eval/metrics.py so older runs get the new columns (e.g. task_score_all).
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.metrics import failure_category, summarize  # noqa: E402

RES = ROOT / "eval" / "results"
old = pd.read_csv(RES / "all_runs.csv") if (RES / "all_runs.csv").exists() else pd.DataFrame()
rows = []
for f in sorted(RES.glob("*/*/per_case.jsonl")):
    recs = [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
    for r in recs:
        errs = " ".join(r.get("errors_final", []))
        # runs before patch 4 stored 0.0 s for calls that hit the client read timeout; the true time is at least
        # the timeout, so record it as that lower bound instead of 0 (which made the slow model look fast)
        if r.get("latency_s", 0) == 0 and "call failed" in errs and "read timeout=" in errs:
            r["latency_s"] = float(errs.split("read timeout=")[1].split(")")[0])
        r["failure_category"] = failure_category(r, r.get("scores"))   # re-label with the current taxonomy
    tag = f.parent.name
    for prompt in sorted({r["prompt"] for r in recs}):
        rs = [r for r in recs if r["prompt"] == prompt]
        s = summarize(rs)
        meta = old[(old.get("run_tag") == tag) & (old.get("prompt") == prompt)] if len(old) else pd.DataFrame()
        base = meta.iloc[-1].to_dict() if len(meta) else {"prompt": prompt, "prompt_id": prompt.split("@")[0],
                                                          "version": prompt.split("@")[1], "model": rs[0]["model"],
                                                          "run_tag": tag, "timestamp": tag.split("_")[0]}
        base.update(s)
        base["failure_categories"] = str(s["failure_categories"])
        rows.append(base)
pd.DataFrame(rows).to_csv(RES / "all_runs.csv", index=False)
print(f"{len(rows)} prompt-runs re-summarised -> {RES / 'all_runs.csv'}")
