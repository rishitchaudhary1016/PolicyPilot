# PolicyPilot evaluation - suite `all`, AI `gemini`

Generated 2026-12-18 11:13 by `eval/run_eval.py`. Fresh database; every question asked through the real pipeline (embedding -> company-filtered vector search -> answer/refusal).

> **Gemini mode (free tier)**: chat models `gemini-3.5-flash, gemini-3.5-flash-lite`, embeddings `gemini-embedding-001-768`. Answers below cover **22 of 231 questions** - a fixed random sample that mixes companies and question types, grown day by day with `--resume`. Search quality and leak checks cover all 231. Engines in the answers: gemini:gemini-3.5-flash, gemini:gemini-3.5-flash-lite. Answers written by the offline engine are never counted as Gemini answers.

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
| fictional: ALL | 13 | 100.0% (13/13) | 100.0% (13/13) | n/a | 0 | 0/3 | **0** | **0** | n/a |
| fictional: Infosphere Technologies | 5 | 100.0% (5/5) | 100.0% (5/5) | n/a | 0 | 0/1 | **0** | **0** | n/a |
| fictional: NimbusCart | 4 | 100.0% (4/4) | 100.0% (4/4) | n/a | 0 | 0/2 | **0** | **0** | n/a |
| fictional: CarePoint Hospitals | 4 | 100.0% (4/4) | 100.0% (4/4) | n/a | 0 | 0/0 | **0** | **0** | n/a |
| real: ALL | 9 | 100.0% (7/7) | 100.0% (7/7) | 100.0% (2/2) | 0 | 0/0 | **0** | **0** | n/a |
| real: Basecamp (37signals) handbook | 8 | 100.0% (6/6) | 100.0% (6/6) | 100.0% (2/2) | 0 | 0/0 | **0** | **0** | n/a |
| real: GitLab handbook (excerpt) | 1 | 100.0% (1/1) | 100.0% (1/1) | n/a | 0 | 0/0 | **0** | **0** | n/a |

Latency is not shown for Gemini mode: the script waits out the free tier's per-minute limits and spreads answers over several days, so time measures the waiting, not the app.

### By question type

| Type | Correct |
|---|---|
| cross_company | 100.0% (1/1) |
| fact | 100.0% (17/17) |
| unanswerable | 100.0% (1/1) |
| version | 100.0% (3/3) |

## Failures (0)

