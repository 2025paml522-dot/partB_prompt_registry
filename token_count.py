"""Proves the registry has >= 4,000 prompt tokens and no prompt < 500 tokens (brief constraint 4).

  python token_count.py                       # tokenizer: Hugging Face Qwen3-8B (default, exact)
  python token_count.py --method ollama --model qwen3:8b   # exact count from the running model (incl. chat template)
  python token_count.py --method tiktoken     # o200k_base (gpt-oss family tokenizer)

"Static" tokens = system prompt + template + business rules + few-shots + output schema, i.e. everything
except the case input. Counted per prompt VERSION; the registry total uses the production version of each id.
Writes docs/token_counts.csv for the report's prompt-inventory table.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from registry.registry import PromptRegistry  # noqa: E402

PLACEHOLDER_INPUT = {  # minimal valid inputs so the template renders; their tokens are subtracted
    "issue_normaliser": {"issue_ref": "RPM-000", "source_doc": "placeholder", "raw_text": "placeholder note"},
}


def counter(method: str, model: str | None, hf_name: str):
    if method == "hf":
        from transformers import AutoTokenizer  # pip install transformers
        tok = AutoTokenizer.from_pretrained(hf_name)
        return lambda msgs: len(tok.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True)), f"hf:{hf_name}"
    if method == "tiktoken":
        import tiktoken
        enc = tiktoken.get_encoding("o200k_base")
        return lambda msgs: sum(len(enc.encode(m["content"])) + 4 for m in msgs), "tiktoken:o200k_base"
    if method == "ollama":
        import requests
        def f(msgs):
            r = requests.post("http://localhost:11434/api/chat", json={"model": model, "messages": msgs, "stream": False,
                                                                       "think": False, "options": {"num_predict": 1}}, timeout=600)
            return r.json()["prompt_eval_count"]
        return f, f"ollama:{model}"
    if method == "approx":
        return lambda msgs: sum(len(m["content"]) for m in msgs) // 4, "approx chars/4 (NOT for the report)"
    raise ValueError(method)


def first_case_input(pid: str) -> dict:
    for line in (ROOT / "data" / "golden_set.jsonl").read_text(encoding="utf-8").splitlines():
        if line.startswith("{"):
            r = json.loads(line)
            if r["prompt_id"] == pid:
                return r["input"]
    return PLACEHOLDER_INPUT[pid]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", default="hf", choices=["hf", "ollama", "tiktoken", "approx"])
    ap.add_argument("--model", default="qwen3:8b")
    ap.add_argument("--hf-name", default="Qwen/Qwen3-8B")
    a = ap.parse_args()
    count, label = counter(a.method, a.model, a.hf_name)
    reg = PromptRegistry()
    rows = []
    for pid in reg.ids():
        for v in sorted(reg.entries[pid]):
            p = reg.get(pid, v)
            inp = first_case_input(pid)
            msgs = p.render(inp)
            total = count(msgs)
            inp_tok = count([{"role": "user", "content": p.input_model.model_validate(inp).model_dump_json()}])
            rows.append({"prompt_id": pid, "version": v, "status": p.entry.status, "role": p.entry.task_type,
                         "static_tokens": total - inp_tok, "rendered_with_example_input": total,
                         "few_shots": len(p.entry.few_shots), "input_schema": p.entry.input_schema.split(".")[-1],
                         "output_schema": p.entry.output_schema.split(".")[-1], "tokenizer": label})
    prod = {pid: reg._resolve_version(pid, "production") for pid in reg.ids()}
    total = sum(r["static_tokens"] for r in rows if prod[r["prompt_id"]] == r["version"])
    w = max(len(r["prompt_id"]) for r in rows)
    print(f"Tokenizer: {label}\n")
    print(f"{'prompt_id':<{w}}  version  status      role            static_tokens")
    for r in rows:
        flag = "  <-- below 500!" if r["static_tokens"] < 500 else ""
        print(f"{r['prompt_id']:<{w}}  {r['version']:<7}  {r['status']:<10}  {r['role']:<14}  {r['static_tokens']:>6}{flag}")
    print(f"\nRegistry total (production versions): {total} tokens  ->  {'OK (>= 4000)' if total >= 4000 else 'BELOW 4000'}")
    (ROOT / "docs").mkdir(exist_ok=True)
    with open(ROOT / "docs" / "token_counts.csv", "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)


if __name__ == "__main__":
    main()
