# Part B – cross-model results

## 1. Results (prompt x model, production versions)

| prompt                      | model              | decoding   | schema valid (1st / repaired)   | task metric (all / valid only)   | extra             | p50 / p95 s     | avg tokens in/out   |   est_cost_usd |   business_rule_violations |
|:----------------------------|:-------------------|:-----------|:--------------------------------|:---------------------------------|:------------------|:----------------|:--------------------|---------------:|---------------------------:|
| issue_normaliser@1.0.0      | qwen3:8b           | json       | 100% / 100%                     | 0.917 / 0.917                    | cat macro-F1 0.56 | 46.8 / 104.7    | 1530 / 63           |              0 |                          0 |
| disposition_validator@1.0.0 | qwen3:8b           | json       | 100% / 100%                     | 0.833 / 0.833                    |                   | 65.2 / 167.8    | 1982 / 132          |              0 |                          0 |
| rca_writer@1.0.0            | qwen3:8b           | json       | 100% / 100%                     | 1.000 / 1.000                    | judge 1-5 5.00    | 191.4 / 200.0   | 2293 / 370          |              0 |                          0 |
| disposition_validator@1.0.0 | deepseek-r1:8b     | json       | 100% / 100%                     | 0.944 / 0.944                    |                   | 285.1 / 1148.3  | 1964 / 1086         |              0 |                          0 |
| rca_writer@1.0.0            | deepseek-r1:8b     | json       | 50% / 50%                       | 0.500 / 1.000                    |                   | 1523.7 / 1800.0 | 1512 / 1669         |              0 |                          0 |
| issue_normaliser@1.0.0      | deepseek-r1:8b     | json       | 100% / 100%                     | 0.972 / 0.972                    | cat macro-F1 0.73 | 173.3 / 257.1   | 1512 / 487          |              0 |                          0 |
| disposition_validator@1.0.0 | openai/gpt-oss-20b | json       | 100% / 100%                     | 1.000 / 1.000                    |                   | 1.2 / 1.5       | 2042 / 264          |              0 |                          0 |
| issue_normaliser@1.0.0      | openai/gpt-oss-20b | json       | 83% / 83%                       | 0.806 / 0.967                    | cat macro-F1 0.83 | 1.0 / 1.8       | 1869 / 176          |              0 |                          1 |
| rca_writer@1.0.0            | openai/gpt-oss-20b | json       | 100% / 100%                     | 1.000 / 1.000                    |                   | 1.5 / 3.1       | 2380 / 553          |              0 |                          0 |
| issue_classifier@1.1.0      | qwen3:8b           | json       | 83% / 83%                       | 0.389 / 0.467                    | sev macro-F1 0.37 | 90.2 / 140.1    | 2652 / 120          |              0 |                          1 |
| issue_classifier@1.1.0      | deepseek-r1:8b     | json       | 67% / 67%                       | 0.500 / 0.750                    | sev macro-F1 1.00 | 1507.5 / 1800.0 | 1490 / 1648         |              0 |                          0 |
| issue_classifier@1.1.0      | openai/gpt-oss-20b | json       | 100% / 100%                     | 0.500 / 0.500                    | sev macro-F1 0.62 | 1.2 / 1.3       | 2303 / 176          |              0 |                          0 |

## 2. Failure categories

| prompt                      | model              |   ok |   wrong_class |   hallucinated_or_wrong_field |   timeout |   schema_break |   business_rule_break |
|:----------------------------|:-------------------|-----:|--------------:|------------------------------:|----------:|---------------:|----------------------:|
| issue_normaliser@1.0.0      | qwen3:8b           |    4 |             2 |                             0 |         0 |              0 |                     0 |
| disposition_validator@1.0.0 | qwen3:8b           |    3 |             0 |                             3 |         0 |              0 |                     0 |
| rca_writer@1.0.0            | qwen3:8b           |    6 |             0 |                             0 |         0 |              0 |                     0 |
| disposition_validator@1.0.0 | deepseek-r1:8b     |    5 |             0 |                             1 |         0 |              0 |                     0 |
| rca_writer@1.0.0            | deepseek-r1:8b     |    3 |             0 |                             0 |         2 |              1 |                     0 |
| issue_normaliser@1.0.0      | deepseek-r1:8b     |    5 |             1 |                             0 |         0 |              0 |                     0 |
| disposition_validator@1.0.0 | openai/gpt-oss-20b |    6 |             0 |                             0 |         0 |              0 |                     0 |
| issue_normaliser@1.0.0      | openai/gpt-oss-20b |    4 |             1 |                             0 |         0 |              0 |                     1 |
| rca_writer@1.0.0            | openai/gpt-oss-20b |    6 |             0 |                             0 |         0 |              0 |                     0 |
| issue_classifier@1.1.0      | qwen3:8b           |    1 |             2 |                             2 |         0 |              0 |                     1 |
| issue_classifier@1.1.0      | deepseek-r1:8b     |    2 |             0 |                             2 |         2 |              0 |                     0 |
| issue_classifier@1.1.0      | openai/gpt-oss-20b |    2 |             2 |                             2 |         0 |              0 |                     0 |

## 3. Version comparison

| prompt                 | model    | decoding   | schema valid (1st / repaired)   | task metric (all / valid only)   | extra             | p50 / p95 s   | avg tokens in/out   |   est_cost_usd |   business_rule_violations |
|:-----------------------|:---------|:-----------|:--------------------------------|:---------------------------------|:------------------|:--------------|:--------------------|---------------:|---------------------------:|
| issue_classifier@1.0.0 | qwen3:8b | json       | 50% / 67%                       | 0.556 / 0.833                    | sev macro-F1 1.00 | 103.2 / 168.7 | 1645 / 226          |              0 |                          3 |
| issue_classifier@1.1.0 | qwen3:8b | json       | 83% / 83%                       | 0.389 / 0.467                    | sev macro-F1 0.37 | 90.2 / 140.1  | 2652 / 120          |              0 |                          1 |


## 4. Option (b) – per-prompt model selection

| prompt | chosen model | why | runner-up |
|---|---|---|---|
| disposition_validator | **openai/gpt-oss-20b** | task 1.000 (best 1.000), valid 100%, p95 1.5s | deepseek-r1:8b (0.944) |
| issue_classifier | **openai/gpt-oss-20b** | task 0.500 (best 0.500), valid 100%, p95 1.3s | deepseek-r1:8b (0.500) |
| issue_normaliser | **deepseek-r1:8b** | task 0.972 (best 0.972), valid 100%, p95 257.1s – NO model passed the gates | qwen3:8b (0.917) |
| rca_writer | **openai/gpt-oss-20b** | task 1.000 (best 1.000), valid 100%, p95 3.1s | qwen3:8b (1.000) |

## 5. Option (a) – migration gate check qwen3:8b -> openai/gpt-oss-20b

Gates: schema-valid after repair >= 95%, task-metric drop <= 2 points, p95 latency <= 60s

| prompt | current task / valid / p95 | target task / valid / p95 | gate |
|---|---|---|---|
| disposition_validator | 0.833 / 100% / 167.8s | 1.000 / 100% / 1.5s | PASS |
| issue_classifier | 0.389 / 83% / 140.1s | 0.500 / 100% / 1.3s | PASS |
| issue_normaliser | 0.917 / 100% / 104.7s | 0.806 / 83% / 1.8s | FAIL |
| rca_writer | 1.000 / 100% / 200.0s | 1.000 / 100% / 3.1s | PASS |