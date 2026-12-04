# Part B – Versioned Prompt Registry: HEAL RPM defect triage (Infoforte)

Individual submission – Biju Krishna – PCAM ZG516 Assignment 2.

HEAL RPM is Infoforte's remote patient monitoring product (web portal + mobile app for Super Admins, Client Admins,
Team Leaders and Caregivers in care homes). Testers log short, informal notes; the Product Manager triages them, the
Team Leader decides the outcome, and P1/P2 or reopened fixes need an RCA for the client. This registry automates
that chain with four prompts:

```
tester note ─► issue_normaliser ─► issue_classifier ─► disposition_validator ─► rca_writer ─► client RCA
               (extraction)        (classification)    (validation)            (generation)
```

| Prompt | Role | Versions | Input schema | Output schema | Business-rule validators |
|---|---|---|---|---|---|
| issue_normaliser | extraction | 1.0.0 | NormaliserInput | NormalisedIssue | BR-N1 question/change request ⇒ not a defect; BR-N2 unknown platform ⇒ listed as missing |
| issue_classifier | classification | 1.0.0, **1.1.0** | ClassifierInput | Triage | BR-T1 assignee by priority (PM triage); BR-T2 SLA by priority; BR-T3 clinical override (alerts/vitals/escalations/notifications ≥ P2) |
| disposition_validator | validation | 1.0.0 | ValidatorInput | DispositionReport | BR-D1 RCA rule (fixed & P1/P2 or reopened); BR-D2 next action by disposition; BR-D3 SLA |
| rca_writer | generation | 1.0.0 | RCAInput | RCAReport | BR-R1 action due dates by priority; BR-R2 patient-safety assessment for clinical modules; BR-R3 masking confirmed |

Data: `data/issue_catalogue.csv` (123 real QA issues, labelled; root causes reconstructed, see `data/DATA_STATEMENT.md`),
`data/golden_set.jsonl` (24 cases, 6 per prompt, 10 edge/adversarial, built by `data/build_golden.py`).

## Setup (Windows, CPU)

```powershell
python -m venv .venv; .venv\Scripts\activate
pip install -r requirements.txt
ollama pull qwen3:8b; ollama pull deepseek-r1:8b; ollama pull gpt-oss:20b
python -m pytest -q tests            # 16 tests, no model needed
```

## ONE command to reproduce the evaluation

```powershell
python eval/evaluate.py --model qwen3:8b
```

Other models: `--model deepseek-r1:8b`, `--model gpt-oss:20b` (or hosted: `--model openai/gpt-oss-20b --registry-model
gpt-oss:20b --provider groq`, needs `GROQ_API_KEY`). Version comparison: `--prompts issue_classifier --prompt-version
issue_classifier=1.0.0`. On a CPU add `--no-judge` and run the judge once on `rca_writer` (see below).
Each stage receives the gold upstream input (teacher forcing). Seed 42, temperature from the registry entry.
Outputs: `eval/results/<model>/<run>/per_case.jsonl`, `summary.csv`, `eval/results/all_runs.csv`.
Hosted runs: latency excludes rate-limit waits; calls that hit the client timeout are logged as `timeout`.

## Reported results (Dec 2026)

Three models: qwen3:8b and deepseek-r1:8b (Ollama, Q4_K_M, 8-thread laptop CPU, no GPU) and openai/gpt-oss-20b (Groq).
The committed `eval/results/` folder holds every run used in the report; `eval/results/comparison.md` is the final
comparison. Reproduce with the commands below; on CPU expect about 1-2 h per local model.

## Other commands

| Command | Purpose |
|---|---|
| `python data/build_golden.py` | rebuild `golden_set.jsonl` from `golden_selection.yaml` + catalogue (schema-checked) |
| `python eval/evaluate.py --validate-golden` | check golden set: schemas, ≥20 cases, ≥4 edge, no few-shot leakage |
| `python token_count.py --method ollama --model qwen3:8b` | tokens per prompt with the model's own tokenizer → `docs/token_counts.csv` |
| `python eval/evaluate.py --model qwen3:8b --prompts rca_writer --judge qwen3:8b` | RCA run with LLM judge |
| `python eval/calibrate_judge.py` | judge vs ≥5 human scores in `data/human_scores.csv` |
| `python eval/compare_models.py --current qwen3:8b --target openai/gpt-oss-20b` | results table, failures, version diff, model selection, migration gates → `eval/results/comparison.md` (use the model name as it appears in `all_runs.csv`) |
| `python eval/resummarize.py` | rebuild `all_runs.csv` from every `per_case.jsonl` with the current metrics (no model calls) |
| `python eval/export_for_human_scoring.py` | blind RCA review sheet + `data/human_scores.csv` rows to fill (1-5) |
| `python eval/export_failures.py [--model m] [--case V2,C1]` | every non-ok case with input / expected / output / errors → `eval/results/failures.md` |
| `python pipeline.py --model qwen3:8b --row 26` | live end-to-end run of all 4 prompts on one catalogue issue |
| `python registry/registry.py` | list prompts, versions, owners |

## Registry API

```python
from registry.registry import PromptRegistry
reg = PromptRegistry()
p = reg.get("issue_classifier", version="1.1.0", model="deepseek-r1:8b")   # or "production" / "latest"
messages = p.render({"issue": {...}, "environment": "uat_qa"})             # input validated first
p.params                                                                   # defaults ⊕ model variant
triage = p.parse(model_text)                                               # output + business rules validated
print(reg.diff("issue_classifier", "1.0.0", "1.1.0"))
```
