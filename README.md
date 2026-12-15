# 🧭 PolicyPilot

**Multi-company HR policy assistant with grounded answers.** A company creates a private workspace, HR uploads its policy documents, and employees ask questions. Answers come **only from that company's own current documents**, with the source shown (document, version, page/section). When the documents don't cover a question, PolicyPilot says so and routes it to HR instead of inventing an answer.

| | |
|---|---|
| Frontend | React 19 + Vite |
| Backend | FastAPI (Python) |
| Database | PostgreSQL + pgvector (SQLite fallback for quick local runs/tests) |
| AI | Google Gemini (answers + `gemini-embedding-001`), plus a free offline mock mode |
| Quality | 36 pytest tests (on SQLite **and** Postgres/pgvector in GitHub Actions) + evaluation on 173 questions |
| Run | `run.bat` / `run.sh`, or `docker compose up` |

## Features
1. **Workspaces & roles**: owner / HR / employee, JWT login, invite links, strict per-company isolation.
2. **Documents with versions**: PDF, DOCX, TXT, MD. A new version replaces the old one for answering immediately.
3. **Grounded Q&A (RAG)**: company-filtered vector search, then an answer with citations, or a refusal. HR-only documents are never used for employees.
4. **Contradiction alerts**: every upload is checked against the company's other documents ("Leave Policy says 21 days, Handbook says 18").
5. **HR Questions Inbox**: unanswered questions grouped by similarity, answered once for everyone, by typing or 🎤 speech; employees track them under *My Questions* and get notified.
6. **HR answers become knowledge**: saved answers answer future similar questions instantly ("HR answer, <date>"). They are flagged for re-checking when a related policy changes.
7. **Missing-answers report**: "2 employees asked about WFH allowance - not covered in your documents".
8. **What changed**: employees see a short summary of each policy update.

## Quick start (Windows)
```powershell
.\run.bat
```
Opens http://localhost:8000 with 3 fictional demo companies (password `demo1234`; click a name on the login page).
Add `GEMINI_API_KEY=...` to `.env` for real AI answers; without it the app runs in mock mode.

Other commands: `run.bat test` (tests), `run.bat build` (rebuild the frontend), `docker compose up --build` (Postgres + pgvector).

## Evaluation (mock AI, 173 questions over 3 fictional companies)
| Metric | Result |
|---|---|
| Cross-company leaks | **0** |
| HR-only document leaks | **0** |
| Outdated-version answers | **0 / 14** |
| Correct refusals | 96.8% (30/31) |
| Answer accuracy | 90.7% (127/140) |
| Citation correctness | 99.3% |

On **real public handbooks** (Basecamp, GitLab; 58 questions never used for tuning): 0 leaks, 100% correct refusals, 78.7% answer accuracy. The handbook files are not openly licensed, so they stay local and are not in this repo.

Full reports and honest limits: [eval/reports/fictional_mock.md](eval/reports/fictional_mock.md), [eval/reports/real_mock.md](eval/reports/real_mock.md). Mock mode is the *floor* (no LLM). Run `python eval/run_eval.py --mode gemini` with a key for real-AI numbers.

## Project layout
```
backend/app/        FastAPI app (routers/, services/ai.py, retrieval.py, qa.py, documents.py ...)
backend/tests/      pytest suite: isolation, Q&A, roles, inbox/cache, insights, parsing
frontend/src/       React pages and components
data/companies/     fictional company documents with deliberate traps
eval/               question sets, runner, reports
docs/               explanation document (PDF + markdown)
```

## Deployment
See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md): Render (free Docker web service) + Neon (free PostgreSQL with pgvector).

All companies, people and documents in `data/companies/` are fictional.
