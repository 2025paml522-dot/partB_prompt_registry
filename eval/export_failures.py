"""Write every non-ok case of the latest run per (model, prompt) to eval/results/failures.md for error analysis.

  python eval/export_failures.py                        # all models
  python eval/export_failures.py --model qwen3:8b --case V2,C1
Shows the golden input, the expected output, what the model returned (or its raw text), the validation errors,
the per-field scores and the failure category - the material for the report's annotated examples.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.evaluate import load_golden  # noqa: E402
from eval.metrics import failure_category  # noqa: E402

RES = ROOT / "eval" / "results"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None)
    ap.add_argument("--case", default=None, help="comma-separated case ids, e.g. V2,C1 (default: all non-ok)")
    a = ap.parse_args()
    want = set(a.case.split(",")) if a.case else None
    golden = {c["case_id"]: c for c in load_golden()}

    latest = {}   # (model, prompt) -> records of the most recent run that has that prompt
    for f in sorted(RES.glob("*/*/per_case.jsonl")):
        recs = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
        for p in {r["prompt"] for r in recs}:
            rs = [r for r in recs if r["prompt"] == p and r.get("provider") != "mock"]
            if rs:
                latest[(rs[0]["model"], p)] = (f.parent.name, rs)

    md = ["# Failure cases (latest run per model and prompt)", ""]
    n = 0
    for (model, prompt), (tag, rs) in sorted(latest.items()):
        if a.model and model != a.model:
            continue
        for r in rs:
            cat = failure_category(r, r.get("scores"))
            if (want and r["case_id"] not in want) or (not want and cat == "ok"):
                continue
            n += 1
            g = golden.get(r["case_id"], {})
            md += [f"## {r['case_id']} · {prompt} · {model} · {cat}", "",
                   f"run `{tag}` · category {r.get('category')} · difficulty {r.get('difficulty')} · "
                   f"latency {r.get('latency_s', 0):.1f}s · repair {r.get('repair_method') or '-'}", "",
                   "**Input**", "```json", json.dumps(g.get("input"), indent=2, ensure_ascii=False), "```",
                   "**Expected**", "```json", json.dumps(r.get("expected"), indent=2, ensure_ascii=False), "```",
                   "**Model output**", "```json",
                   json.dumps(r["output"], indent=2, ensure_ascii=False) if r.get("output") else (r.get("raw_first") or "(none)")[:3000],
                   "```"]
            errs = (r.get("errors_first_pass") or []) + (r.get("errors_final") or [])
            if errs:
                md += ["**Validation / call errors**", ""] + [f"- {e}" for e in errs] + [""]
            if r.get("scores"):
                md += ["**Scores**", "```json", json.dumps(r["scores"], indent=2), "```"]
            md += ["**Your annotation:** what went wrong, and why", ""]
    out = RES / "failures.md"
    out.write_text("\n".join(md), encoding="utf-8")
    print(f"{n} cases -> {out}")


if __name__ == "__main__":
    main()
