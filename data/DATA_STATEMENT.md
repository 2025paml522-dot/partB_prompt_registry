# Data Handling Statement (Part B) – HEAL RPM defect triage

**Source.** The 123 issues in `data/issue_catalogue.csv` are real entries from the HEAL RPM QA/UAT issue logs kept by
Infoforte between December 2025 and March 2026 (web portal and mobile app test rounds). Each issue was restated in
neutral wording and labelled by me (module, issue type, priority, assignment, resolver team, disposition) following the
team's triage process and `registry/business_rules.yaml`.

**Reconstructed fields.** The original logs record the outcome (fixed, not a bug, by design, duplicate …) and the
Team Leader's note, but not the technical root cause. The columns `root_cause_category`, `root_cause`, `fix_done`,
`preventive_action` and `retest_result` were **reconstructed after the fact** and are marked as such in the
`rca_provenance` column; four open issues carry a hypothesis only and are not used as RCA ground truth.
<!-- If the Team Leader confirms some RCAs, list the rows here and change their rca_provenance to "confirmed". -->

**Synthetic cases.** Two golden cases (N6 long multi-issue note, C6 prompt-injection report) were written to test
edge behaviour and are tagged `synthetic` in `golden_set.jsonl`.

**Masking.** No patient data appears in the logs. Developer names were removed (the `assignee_in_log` column was dropped
and names replaced by "DEV"); tenants are referred to generically; internal host names were removed. Screenshots
attached to the original logs are not part of this repository.

**Ground truth and checking.** Expected outputs come from my labels in the catalogue plus deterministic business
rules (assignment by priority, SLA hours, RCA rule, next action). `python data/build_golden.py` rebuilds the golden set
and validates every case against the Pydantic input and output schemas; `python eval/evaluate.py --validate-golden`
re-checks it.

**AI-assistant declaration.** An AI coding assistant (Claude) was used for boilerplate code (registry loader, schemas
structure, evaluation harness, metrics, scripts), to parse the original QA logs into a first catalogue, to propose the
golden-set selection, and to draft the structure of the prompt instructions. The business rules, the labels in the
issue catalogue, the final prompt wording and all analysis are my own work.
