"""Cross-model comparison + per-prompt model selection + migration-plan evidence (Task B5).

  python eval/compare_models.py                    # uses eval/results/all_runs.csv (latest run per prompt x model x version)
  python eval/compare_models.py --current qwen3:8b --target gpt-oss:20b

Writes eval/results/comparison.md with:
  1. results table (prompt x model): schema valid 1st pass / after repair, task metric, p50/p95, tokens, cost
  2. error analysis by failure category
  3. version comparison (prompts with >= 2 versions)
  4. option (b) per-prompt model selection under quality gates
  5. option (a) migration gate check current -> target
"""
from __future__ import annotations

import argparse
import ast
from pathlib import Path

import pandas as pd

RES = Path(__file__).resolve().parent / "results"

GATES = {"schema_valid_after_repair": 0.95, "max_task_drop": 0.02, "max_p95_latency_s": 60.0}


def latest(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values("timestamp")
    return df.groupby(["prompt_id", "version", "model", "decoding"], as_index=False).tail(1)


def table(df: pd.DataFrame) -> str:
    d = df.copy()
    d["schema valid (1st / repaired)"] = d.apply(lambda r: f"{r.schema_valid_first_pass:.0%} / {r.schema_valid_after_repair:.0%}", axis=1)
    d["task metric (all / valid only)"] = d.apply(lambda r: f"{r.get('task_score_all', r.task_score):.3f} / {r.task_score:.3f}", axis=1)
    d["p50 / p95 s"] = d.apply(lambda r: f"{r.p50_latency_s:.1f} / {r.p95_latency_s:.1f}", axis=1)
    d["avg tokens in/out"] = d.apply(lambda r: f"{r.avg_input_tokens:.0f} / {r.avg_output_tokens:.0f}", axis=1)
    d["extra"] = d.apply(_extra, axis=1)
    cols = ["prompt", "model", "decoding", "schema valid (1st / repaired)", "task metric (all / valid only)", "extra", "p50 / p95 s",
            "avg tokens in/out", "est_cost_usd", "business_rule_violations"]
    return d[cols].to_markdown(index=False)


def _extra(r):
    parts = []
    for k, lab in (("macro_f1_severity", "sev macro-F1"), ("macro_f1_category", "cat macro-F1"), ("judge_score_mean", "judge 1-5")):
        if k in r and pd.notna(r[k]):
            parts.append(f"{lab} {r[k]:.2f}")
    return ", ".join(parts)


def _ts(df):
    """compare on task_score_all (invalid outputs = 0); older runs without it fall back to task_score"""
    df = df.copy()
    if "task_score_all" in df:
        df["task_score"] = df["task_score_all"].fillna(df["task_score"])
    return df


def select(df: pd.DataFrame) -> str:
    df = _ts(df)
    lines = ["| prompt | chosen model | why | runner-up |", "|---|---|---|---|"]
    for pid, g in df.groupby("prompt_id"):
        g = g.copy()
        ok = g[(g.schema_valid_after_repair >= GATES["schema_valid_after_repair"]) & (g.p95_latency_s <= GATES["max_p95_latency_s"])]
        pool = ok if len(ok) else g
        best_q = pool.task_score.max()
        near = pool[pool.task_score >= best_q - GATES["max_task_drop"]]          # within 2 points of the best
        pick = near.sort_values(["p95_latency_s", "avg_output_tokens"]).iloc[0]  # then cheapest/fastest
        others = g[g.model != pick.model].sort_values("task_score", ascending=False)
        ru = f"{others.iloc[0].model} ({others.iloc[0].task_score:.3f})" if len(others) else "-"
        why = (f"task {pick.task_score:.3f} (best {best_q:.3f}), valid {pick.schema_valid_after_repair:.0%}, "
               f"p95 {pick.p95_latency_s:.1f}s" + ("" if len(ok) else " – NO model passed the gates"))
        lines.append(f"| {pid} | **{pick.model}** | {why} | {ru} |")
    return "\n".join(lines)


def migration(df: pd.DataFrame, cur: str, tgt: str) -> str:
    df = _ts(df)
    out = [f"Gates: schema-valid after repair >= {GATES['schema_valid_after_repair']:.0%}, task-metric drop <= "
           f"{GATES['max_task_drop']*100:.0f} points, p95 latency <= {GATES['max_p95_latency_s']:.0f}s",
           "", "| prompt | current task / valid / p95 | target task / valid / p95 | gate |", "|---|---|---|---|"]
    for pid, g in df.groupby("prompt_id"):
        c, t = g[g.model == cur], g[g.model == tgt]
        if c.empty or t.empty:
            continue
        c, t = c.iloc[0], t.iloc[0]
        passed = (t.schema_valid_after_repair >= GATES["schema_valid_after_repair"] and
                  t.task_score >= c.task_score - GATES["max_task_drop"] and t.p95_latency_s <= GATES["max_p95_latency_s"])
        out.append(f"| {pid} | {c.task_score:.3f} / {c.schema_valid_after_repair:.0%} / {c.p95_latency_s:.1f}s | "
                   f"{t.task_score:.3f} / {t.schema_valid_after_repair:.0%} / {t.p95_latency_s:.1f}s | {'PASS' if passed else 'FAIL'} |")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--current", default="qwen3:8b")
    ap.add_argument("--target", default="gpt-oss:20b")
    ap.add_argument("--decoding", default="json")
    a = ap.parse_args()
    df = pd.read_csv(RES / "all_runs.csv")
    df = df[df.provider != "mock"] if (df.provider != "mock").any() else df
    df = latest(df)
    main_df = df[df.decoding == a.decoding]
    prod = main_df.sort_values("version").groupby(["prompt_id", "model"], as_index=False).tail(1)  # newest version per prompt
    md = ["# Part B – cross-model results", "", "## 1. Results (prompt x model, production versions)", "", table(prod)]
    md += ["", "## 2. Failure categories", ""]
    fc = []
    for _, r in prod.iterrows():
        d = ast.literal_eval(r.failure_categories) if isinstance(r.failure_categories, str) else {}
        fc.append({"prompt": r.prompt, "model": r.model, **d})
    md.append(pd.DataFrame(fc).fillna(0).to_markdown(index=False))
    multi = main_df.groupby(["prompt_id", "model"]).version.nunique()
    multi = multi[multi > 1]
    if len(multi):
        md += ["", "## 3. Version comparison", ""]
        for (pid, model) in multi.index:
            md.append(table(main_df[(main_df.prompt_id == pid) & (main_df.model == model)].sort_values("version")))
            md.append("")
    other = df[df.decoding != a.decoding]
    if len(other):
        md += ["", "## Decoding strategies (reported separately from first pass)", "", table(other)]
    md += ["", "## 4. Option (b) – per-prompt model selection", "", select(prod),
           "", f"## 5. Option (a) – migration gate check {a.current} -> {a.target}", "", migration(prod, a.current, a.target)]
    (RES / "comparison.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
