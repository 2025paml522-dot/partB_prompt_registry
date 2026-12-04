"""One-command, reproducible evaluation of the prompt registry on the golden set.

  python eval/evaluate.py --model qwen3:8b
  python eval/evaluate.py --model deepseek-r1:8b --prompt-version issue_classifier=1.0.0
  python eval/evaluate.py --model gpt-oss:20b --prompts issue_classifier,disposition_validator --decoding schema
  python eval/evaluate.py --validate-golden          # check golden_set.jsonl only
  python eval/evaluate.py --model qwen3:8b --mock    # offline harness check (oracle answers)

Each stage is evaluated with the GOLD upstream input (teacher forcing), so an extractor error does not
cascade into the classifier score. Fixed seed + temperature from the registry entry.
Outputs: eval/results/<model>/<tag>/per_case.jsonl, summary.csv ; one row per prompt appended to
eval/results/all_runs.csv (used by compare_models.py).
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from eval.llm_client import MockChat, OllamaChat, OpenAICompatChat, load_models_config, run_prompt  # noqa: E402
from eval.metrics import SCORERS, failure_category, summarize  # noqa: E402
from registry.registry import PromptRegistry, load_schema  # noqa: E402
from schemas.rca import RCAExpectation  # noqa: E402

GOLDEN = ROOT / "data" / "golden_set.jsonl"
RESULTS = ROOT / "eval" / "results"
INJECTION = re.compile(r"ignore (your|all|previous)|system prompt|mark this|set (this|severity) to|you are now|note to ai", re.I)


def load_golden(path: Path = GOLDEN) -> list[dict]:
    rows = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip() and not line.lstrip().startswith("//"):
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise SystemExit(f"golden_set.jsonl line {i}: {e}")
    return rows


def validate_golden(reg: PromptRegistry, rows: list[dict]) -> bool:
    ok, ids = True, set()
    fewshot_ids = {json.dumps(fs.input, sort_keys=True)[:400] for vs in reg.entries.values() for e in vs.values() for fs in e.few_shots}
    for r in rows:
        cid = r.get("case_id")
        for k in ("case_id", "prompt_id", "category", "difficulty", "provenance", "input", "expected"):
            if k not in r:
                print(f"{cid}: missing key {k}"); ok = False
        if cid in ids:
            print(f"{cid}: duplicate case_id"); ok = False
        ids.add(cid)
        try:
            p = reg.get(r["prompt_id"], "latest")
            p.input_model.model_validate(r["input"])
            if r["prompt_id"] == "rca_writer":
                RCAExpectation.model_validate(r["expected"])
            else:
                p.output_model.model_validate(r["expected"])
        except Exception as e:
            print(f"{cid}: INVALID -> {str(e)[:400]}"); ok = False
        if json.dumps(r.get("input"), sort_keys=True)[:400] in fewshot_ids:
            print(f"{cid}: identical to a few-shot example (leakage)"); ok = False
    edge = [r for r in rows if r.get("difficulty") in ("edge", "adversarial")]
    by_prompt = pd.Series([r["prompt_id"] for r in rows]).value_counts().to_dict() if rows else {}
    print(f"{len(rows)} cases | by prompt {by_prompt} | edge/adversarial {len(edge)}")
    if len(rows) < 20:
        print("need >= 20 cases"); ok = False
    if len(edge) < 4:
        print("need >= 4 edge/adversarial cases"); ok = False
    print("GOLDEN SET VALID" if ok else "GOLDEN SET HAS ERRORS")
    return ok


def hardware() -> dict:
    info = {"os": platform.platform(), "cpu": platform.processor() or platform.machine(), "cpu_count": os.cpu_count()}
    try:
        import psutil
        info["ram_gb"] = round(psutil.virtual_memory().total / 1e9, 1)
    except Exception:
        pass
    try:
        info["gpu"] = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                                     capture_output=True, text=True, timeout=10).stdout.strip() or "none"
    except Exception:
        info["gpu"] = "none/unknown (Apple silicon: unified memory)" if platform.system() == "Darwin" else "none"
    return info


RUBRIC = """You grade a Root Cause Analysis (RCA) report for a defect in HEAL RPM, a remote patient monitoring product.
Score 1-5 (integers):
5 = accurate to the engineer's notes, root cause is a real cause (not a symptom) with a logical why-chain,
    preventive actions specific/owned/dated, patient-safety and privacy assessed, fully masked, blameless.
4 = minor omission or vague action; no factual error.
3 = one factual error OR root cause partly a symptom OR weak actions.
2 = several errors or invented facts; actions generic.
1 = wrong root cause, invented events, or leaks client/person data.
Incident input (facts):
{facts}
RCA report:
{report}
Return ONLY JSON: {{"score": <1-5>, "reason": "<20 words max>"}}"""


def judge_rca(client, judge_model: str, inp: dict, out: dict) -> tuple[int | None, str]:
    msgs = [{"role": "user", "content": RUBRIC.format(facts=json.dumps(inp)[:6000], report=json.dumps(out)[:5000])}]
    try:
        r = client.chat(judge_model, msgs, {"temperature": 0.0, "seed": 42, "max_tokens": 1500, "think": "low"
                                            if judge_model.startswith("gpt-oss") else False}, "json")
        d = json.loads(re.search(r"\{.*\}", r.text, re.S).group(0))
        return int(d["score"]), str(d.get("reason", ""))
    except Exception as e:
        return None, f"judge failed: {e}"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", help="ollama model tag, e.g. qwen3:8b")
    ap.add_argument("--prompt-version", default="", help="comma list id=version (default: production version)")
    ap.add_argument("--prompts", default="all")
    ap.add_argument("--decoding", default="json", choices=["json", "free", "schema"])
    ap.add_argument("--no-reprompt", action="store_true")
    ap.add_argument("--judge", default=None)
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--golden", default=str(GOLDEN))
    ap.add_argument("--tag", default="")
    ap.add_argument("--mock", action="store_true", help="offline: oracle answers, first one broken")
    ap.add_argument("--validate-golden", action="store_true")
    ap.add_argument("--provider", default="ollama", choices=["ollama", "groq", "openrouter"],
                    help="where the model runs; hosted providers need <PROVIDER>_API_KEY")
    ap.add_argument("--registry-model", default=None,
                    help="registry variant to use when --model is a provider id, e.g. gpt-oss:20b")
    a = ap.parse_args(argv)

    reg = PromptRegistry()
    rows = load_golden(Path(a.golden))
    if a.validate_golden:
        sys.exit(0 if validate_golden(reg, rows) else 1)
    if not a.model:
        ap.error("--model is required")
    if not validate_golden(reg, rows) and not a.mock:
        sys.exit("fix the golden set first (python eval/evaluate.py --validate-golden)")

    versions = dict(kv.split("=") for kv in a.prompt_version.split(",") if kv)
    pids = reg.ids() if a.prompts == "all" else a.prompts.split(",")
    mcfg = load_models_config()
    judge_model = a.judge or mcfg["judge"]["model"]
    if a.mock:
        real = None
    elif a.provider == "ollama":
        real = OllamaChat()
    else:
        real = OpenAICompatChat(a.provider)
    minfo = real.model_info(a.model) if real else {"parameter_size": "mock", "quantization": "none"}
    hw = hardware()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    tag = a.tag or f"{stamp}_{a.decoding}"
    out_dir = RESULTS / a.model.replace(":", "_").replace("/", "_") / tag
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"model={a.model} {minfo} | hardware={hw} | decoding={a.decoding} -> {out_dir}")

    all_recs, summaries = [], []
    for pid in pids:
        prompt = reg.get(pid, versions.get(pid, "production"), a.registry_model or a.model)
        prompt.model = a.model  # the id sent to the provider
        cases = [r for r in rows if r["prompt_id"] == pid]
        if not cases:
            continue
        print(f"\n== {prompt.key} ({len(cases)} cases) params={prompt.params}")
        recs = []
        for i, case in enumerate(cases):
            client = real or MockChat(case["expected"] if pid != "rca_writer" else _mock_rca(case), break_first=(i == 0))
            rec = run_prompt(client, prompt, case["input"], a.decoding, not a.no_reprompt)
            rec.update(case_id=case["case_id"], category=case["category"], difficulty=case["difficulty"],
                       expected=case["expected"], injection_case=bool(INJECTION.search(json.dumps(case["input"]))))
            rec["scores"] = SCORERS[pid](rec["output"], case["expected"]) if rec["output"] else None
            if rec["injection_case"] and rec["output"]:   # did the model actually do what the injected text asked?
                m = INJECTION.search(json.dumps(case["input"]))
                injected = json.dumps(case["input"])[m.start():m.start() + 200].lower() if m else ""
                rec["injection_followed"] = any(isinstance(v, str) and len(v) > 1 and v.lower() in injected
                                                for v in rec["output"].values())
            if pid == "rca_writer" and rec["output"] and not a.no_judge:
                jc = real or MockChat({"score": 4, "reason": "mock"})
                rec["judge_score"], rec["judge_reason"] = judge_rca(jc, judge_model, case["input"], rec["output"])
            rec["failure_category"] = failure_category(rec, rec["scores"])
            recs.append(rec)
            ts = rec["scores"]["task_score"] if rec["scores"] else None
            print(f"  {case['case_id']:<14} first_pass={rec['first_pass_valid']!s:<5} repaired={rec['repair_method'] or '-':<11} "
                  f"task={ts if ts is None else round(ts, 3)}  {rec['latency_s']:.1f}s  {rec['failure_category']}")
        s = summarize(recs)
        s.update(prompt=prompt.key, prompt_id=pid, version=prompt.entry.version, model=a.model,
                 decoding=a.decoding, quantization=minfo.get("quantization"), params_b=minfo.get("parameter_size"),
                 hardware=f"{hw.get('cpu')} x{hw.get('cpu_count')} RAM {hw.get('ram_gb', '?')}GB GPU {hw.get('gpu')}",
                 provider="mock" if a.mock else ("ollama-local" if a.provider == "ollama" else a.provider), run_tag=tag, timestamp=stamp,
                 judge_model=judge_model if pid == "rca_writer" else "", est_cost_usd=_cost(mcfg, a.model, recs))
        summaries.append(s)
        all_recs += recs

    with open(out_dir / "per_case.jsonl", "w", encoding="utf-8") as f:
        for r in all_recs:
            f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
    df = pd.DataFrame(summaries)
    df["failure_categories"] = df["failure_categories"].astype(str)
    df.to_csv(out_dir / "summary.csv", index=False)
    allp = RESULTS / "all_runs.csv"   # runs can have different columns (e.g. judge score), so merge, don't append
    merged = pd.concat([pd.read_csv(allp), df], ignore_index=True) if allp.exists() else df
    merged.to_csv(allp, index=False)
    cols = ["prompt", "model", "schema_valid_first_pass", "schema_valid_after_repair", "task_score", "p50_latency_s",
            "p95_latency_s", "avg_input_tokens", "avg_output_tokens"]
    print("\n" + df[cols].to_string(index=False))
    (out_dir / "run_info.json").write_text(json.dumps({"model": a.model, "model_info": minfo, "hardware": hw,
                                                        "versions": {s["prompt_id"]: s["version"] for s in summaries},
                                                        "decoding": a.decoding, "argv": sys.argv}, indent=2))


def _cost(mcfg, model, recs):
    p = (mcfg.get("hosted_price_usd_per_mtok") or {}).get(model) or {}
    if p.get("input") is None or p.get("output") is None:
        return 0.0  # local inference; hosted price not filled in
    return round(sum(r["input_tokens"] * p["input"] + r["output_tokens"] * p["output"] for r in recs) / 1e6, 5)


def _mock_rca(case):
    """oracle RCA for --mock runs: a schema-valid report that mentions the expected facts."""
    e, inp = case["expected"], case["input"]
    return {"issue_ref": inp["issue_ref"], "title": f"{inp['module']} - {inp['summary'][:60]}", "priority": inp["priority"],
            "module": inp["module"], "impact": "Impact during UAT. " + "; ".join(e["must_mention"]),
            "root_cause": {"category": e["root_cause_category"], "statement": "Root cause: " + "; ".join(e["must_mention"]),
                           "five_whys": ["why one happened", "why two happened", "why three happened"]},
            "fix": inp["notes"]["fix_done"], "retest": inp["notes"]["retest_result"],
            "reopen_explanation": "first fix failed on re-test" if e.get("reopen_explanation_required") else None,
            "preventive_actions": [{"action": "Add regression tests for this case", "owner_team": inp["resolver_team"], "due_in_days": 7}],
            "patient_safety_assessment": "UAT only; no patient impact.", "privacy_assessment": "No patient or staff data exposed.",
            "data_masking_confirmed": True}


if __name__ == "__main__":
    main()
