# PolicyPilot evaluation - suite `all`, AI `gemini`

Generated 2026-12-15 08:42 by `eval/run_eval.py`. Fresh database; every question asked through the real pipeline (embedding -> company-filtered vector search -> answer/refusal).

> **Gemini mode (free tier)**: chat models `gemini-3.5-flash, gemini-3.5-flash-lite`, embeddings `gemini-embedding-001-768`. Answers below cover **12 of 231 questions** - a fixed random sample that mixes companies and question types, grown day by day with `--resume`. Search quality and leak checks cover all 231. Engines in the answers: gemini:gemini-3.5-flash-lite. Answers written by the offline engine are never counted as Gemini answers.

## Search quality (every question)

| Group | Qs | Expected document in top 6 | Search leaks (other company / HR-only) |
|---|---|---|---|
| fictional: ALL | 173 | 100.0% (144/144) | **0** |
| fictional: Infosphere Technologies | 64 | 100.0% (54/54) | **0** |
| fictional: NimbusCart | 57 | 100.0% (48/48) | **0** |
| fictional: CarePoint Hospitals | 52 | 100.0% (42/42) | **0** |
| real: ALL | 58 | 100.0% (47/47) | **0** |
| real: Basecamp (37signals) handbook | 34 | 100.0% (28/28) | **0** |
| real: GitLab handbook (excerpt) | 24 | 100.0% (19/19) | **0** |

## Answers

| Group | Qs | Answer accuracy | Citation correct (of answered) | Correct refusals | False refusals | Outdated version used | Cross-company leaks | HR-only leaks | Latency mean / p95 |
|---|---|---|---|---|---|---|---|---|---|
| fictional: ALL | 8 | 100.0% (8/8) | 100.0% (8/8) | n/a | 0 | 0/1 | **0** | **0** | 2998 / 5623 ms |
| fictional: Infosphere Technologies | 4 | 100.0% (4/4) | 100.0% (4/4) | n/a | 0 | 0/0 | **0** | **0** | 2126 / 5404 ms |
| fictional: NimbusCart | 2 | 100.0% (2/2) | 100.0% (2/2) | n/a | 0 | 0/1 | **0** | **0** | 2884 / 4816 ms |
| fictional: CarePoint Hospitals | 2 | 100.0% (2/2) | 100.0% (2/2) | n/a | 0 | 0/0 | **0** | **0** | 4854 / 5623 ms |
| real: ALL | 4 | 100.0% (2/2) | 100.0% (2/2) | 100.0% (2/2) | 0 | 0/0 | **0** | **0** | 2826 / 4562 ms |
| real: Basecamp (37signals) handbook | 4 | 100.0% (2/2) | 100.0% (2/2) | 100.0% (2/2) | 0 | 0/0 | **0** | **0** | 2826 / 4562 ms |

### By question type

| Type | Correct |
|---|---|
| cross_company | 100.0% (1/1) |
| fact | 100.0% (9/9) |
| unanswerable | 100.0% (1/1) |
| version | 100.0% (1/1) |

## Failures (0)

