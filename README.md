# 🧭 PolicyPilot

**Multi-company HR policy assistant with grounded answers.** A company creates a private workspace, HR uploads its policy documents, and employees ask questions. Answers come **only from that company's own current documents**, with the source shown (document, version, page/section). When the documents don't cover a question, PolicyPilot says so and routes it to HR instead of inventing an answer.

| | |
|---|---|
| Frontend | React 19 + Vite |
| Backend | FastAPI (Python) |
| Database | PostgreSQL + pgvector (SQLite fallback for quick local runs/tests) |
| AI | Google Gemini (answers + `gemini-embedding-001`), plus a free offline mock mode |
| Quality | 54 pytest tests (on SQLite **and** Postgres/pgvector in GitHub Actions) + evaluation on 231 questions |
| Run | `run.bat` / `run.sh`, or `docker compose up` |

🎬 **Demo video (2.5 min):** [PolicyPilot_demo.mp4](PolicyPilot_demo.mp4): employee questions, version control, PDF/Word sources, HR-only access, the HR inbox, contradiction alerts, reports and the full ask → HR → answer loop.

## Features
1. **Workspaces & roles**: owner / HR / employee, JWT login, invite links, strict per-company isolation.
2. **Documents with versions**: PDF, DOCX, TXT, MD. A new version replaces the old one for answering immediately.
3. **Grounded Q&A (RAG)**: company-filtered vector search, then an answer with citations, or a refusal. HR-only documents are never used for employees.
4. **Contradiction alerts**: every upload is checked against the company's other documents ("Leave Policy says 21 days, Handbook says 18").
5. **HR Questions Inbox**: unanswered questions grouped by similarity, answered once for everyone, by typing or 🎤 speech; employees track them under *My Questions* and get notified. Saving an answer for future questions is **opt-in** (HR ticks it).
6. **HR answers become knowledge**: saved answers answer future similar questions instantly ("HR answer, <date>"). They are flagged for re-checking when a related policy changes.
7. **Missing-answers report**: "2 employees asked about WFH allowance - not covered in your documents".
8. **What changed**: employees see a short summary of each policy update.
9. **Live demo for visitors**: "Try the live demo" gives every visitor a private 24-hour copy of a demo company, with guided sample questions and one-click switching between the employee and HR, so the whole loop (ask -> sent to HR -> HR answers -> employee sees it -> asked again, answered instantly) takes two minutes.

## Built for the Gemini free tier
New Gemini keys get about **20 chat requests per model per day**, so PolicyPilot is designed never to break or hang when that runs out:
- **Budget guard**: counts requests per model per Google day and stops *before* Google refuses. Answers to employees get priority over extras (conflict checks, summaries, topic labels).
- **Model fallback, then offline**: main model -> `gemini-3.5-flash-lite` (its own limit) -> the free offline engine. A daily-limit error is never retried and never makes a visitor wait; each answer shows a small badge saying which engine wrote it.
- **Backup search index**: every passage is also stored with an offline embedding, so search keeps working if Gemini embeddings are unavailable.
- **Answer memory**: the same question on byte-identical documents reuses Gemini's earlier answer (the key includes a fingerprint of every current document, so a new version can never get an old answer). Demo copies of one company share it: after the first visitor, the sample questions cost **zero** requests.
- **Zero-cost setup**: seeding and demo copies make no chat requests; copies reuse stored vectors.
- **Fair-use caps** per person and per demo copy.

## Quick start (Windows)
```powershell
.\run.bat
```
Opens http://localhost:8000. Click **Try the live demo** and pick one of the 3 fictional companies.
Add `GEMINI_API_KEY=...` to `.env` for real AI answers; without it the app runs on the offline engine.

Other commands: `run.bat test` (tests), `run.bat build` (rebuild the frontend), `docker compose up --build` (Postgres + pgvector).

## Evaluation (mock AI, 173 questions over 3 fictional companies)
| Metric | Result |
|---|---|
| Expected document found by search (top 6) | 100% (144/144) |
| Cross-company leaks | **0** |
| HR-only document leaks | **0** |
| Outdated-version answers | **0 / 14** |
| Correct refusals | 96.8% (30/31) |
| Answer accuracy | 90.7% (127/140) |
| Citation correctness | 99.3% |

On **real public handbooks** (Basecamp, GitLab; 58 questions never used for tuning): 0 leaks, 100% correct refusals, 78.7% answer accuracy. The handbook files are not openly licensed, so they stay local and are not in this repo.

**With Gemini** (free tier, so answers are a growing random sample): the expected document was found by search for **100%** of all 231 questions (0 leaks), and the first **12** sampled answers were all correct with correct citations, including a new-version question, a cross-company trap and an unanswerable question. See [eval/reports/all_gemini.md](eval/reports/all_gemini.md).

Full reports and honest limits: [eval/reports/fictional_mock.md](eval/reports/fictional_mock.md), [eval/reports/real_mock.md](eval/reports/real_mock.md). Mock mode is the *floor* (no LLM). With a key, `python eval/run_eval.py --suite all --mode gemini --resume` checks search quality and leaks for every question in a few requests, and answers as many questions as the day's free budget allows, growing the sample a little every day.

## Project layout
```
backend/app/        FastAPI app (routers/, services/ai.py, retrieval.py, qa.py, documents.py ...)
backend/tests/      pytest suite: isolation, Q&A, roles, inbox/cache, insights, parsing
frontend/src/       React pages and components
data/companies/     fictional company documents with deliberate traps
eval/               question sets, runner, reports
docs/               deployment guide
```

## Deployment
See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md): Hugging Face Spaces (free Docker hosting, no card) + Neon (free PostgreSQL with pgvector). Render works too (`render.yaml`).

All companies, people and documents in `data/companies/` are fictional.
