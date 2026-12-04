"""Runs the complete Part B experiment matrix (cross-platform):  python run_all.py
  1. golden-set check   2. token counts   3. 3 models x 4 prompts (production versions, JSON mode)
  4. classifier v1.0.0 vs v1.1.0 on every model   5. schema-constrained decoding (separate experiment, default model)
  6. comparison + model selection + migration gates -> eval/results/comparison.md
"""
import subprocess
import sys

PY = sys.executable
MODELS = ["qwen3:8b", "deepseek-r1:8b", "gpt-oss:20b"]


def run(*args):
    print("\n$", " ".join(args), flush=True)
    r = subprocess.run([PY, *args])
    if r.returncode:
        sys.exit(r.returncode)


run("eval/evaluate.py", "--validate-golden")
run("token_count.py", "--method", "hf")
for m in MODELS:
    run("eval/evaluate.py", "--model", m)
    run("eval/evaluate.py", "--model", m, "--prompts", "issue_classifier", "--prompt-version", "issue_classifier=1.0.0", "--no-judge")
run("eval/evaluate.py", "--model", MODELS[0], "--decoding", "schema", "--no-judge")
run("eval/compare_models.py", "--current", "qwen3:8b", "--target", "gpt-oss:20b")
