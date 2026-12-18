"""PolicyPilot evaluation.

Builds a FRESH database, loads each company's documents into its own
workspace, asks every question in eval/questions/ as an employee (or HR), and
scores the answers. Nothing is mocked except (optionally) the AI itself.

    python eval/run_eval.py --suite fictional --mode mock
    python eval/run_eval.py --suite real --mode mock
    python eval/run_eval.py --suite all --mode gemini --resume            (needs GEMINI_API_KEY)

Gemini mode is built for the FREE tier (about 20 chat requests per model per day):
  * documents and all questions are embedded in batches (a handful of requests in total), so
    RETRIEVAL quality and leak checks cover every question, every run;
  * answers are written by Gemini for as many questions as today's budget allows, in a fixed
    random order that mixes companies and question types (a stratified sample);
  * --resume keeps earlier days' answers (eval/out/progress_*.json), so running once a day
    grows the sample until every question is covered. The report states the sample size.

Metrics (reported separately per suite and per company):
  * answer accuracy      - expected facts present, forbidden (old/other-company) facts absent
  * citation correctness - the expected document is among the cited sources
  * correct refusals     - "not in your documents" questions really go to HR
  * cross-company leaks  - any source or value from another company (MUST be 0)
  * HR-only leaks        - an HR-only document used for an employee (MUST be 0)
  * outdated-version use - an old version's value or citation used
  * latency              - time to answer (embedding + search + generation)
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "eval"

ANSWER_KINDS = {"fact", "version", "restricted_hr", "contradiction"}
REFUSE_KINDS = {"restricted", "unanswerable", "cross_company"}


def norm(s: str) -> str:
    s = s.lower().replace("₹", " ")
    s = re.sub(r"\b(?:inr|rs\.?)\s*(?=\d)", " ", s)   # currency words only before a number ("hours." stays)
    s = re.sub(r"(?<=\d),(?=\d)", "", s)       # 25,000 -> 25000
    return re.sub(r"\s+", " ", s)


def contains(answer: str, fact: str) -> bool:
    a, f = norm(answer), norm(fact)
    if re.fullmatch(r"[\d.]+", f):              # bare number: must not be part of a bigger number
        return re.search(rf"(?<![\d.]){re.escape(f)}(?:\.0+)?(?![\d]|\.\d)", a) is not None   # 700.00 = 700
    return f in a


def regrade(rec: dict, item: dict) -> None:
    """Grade a saved answer again with today's rules (used for --resume and --report-only)."""
    if rec["kind"] not in ANSWER_KINDS:
        return
    facts = item.get("facts_any") or item.get("facts") or []
    check = any if "facts_any" in item else all
    rec["forbid_hit"] = [f for f in item.get("forbid", []) if contains(rec["answer"], f)]
    rec["correct"] = (rec["status"] != "pending_hr" and check(contains(rec["answer"], f) for f in facts)
                      and not rec["forbid_hit"])


def report_only(args) -> None:
    """Rebuild a report from eval/out/results_*.json: no database, no AI requests."""
    out = Path(args.out)
    data = json.loads((out / f"results_{args.suite}_{args.mode}.json").read_text(encoding="utf-8"))
    items = {}
    for qf in (EVAL / "questions").glob("*.json"):
        for item in json.loads(qf.read_text(encoding="utf-8"))["questions"]:
            items[(item["q"], tuple(item.get("facts") or item.get("facts_any") or []))] = item
    for rec in data["results"]:
        item = items.get((rec["question"], tuple(rec.get("facts") or [])))
        if item:
            regrade(rec, item)
    info = data.get("ai")
    if not info:
        sys.path.insert(0, str(ROOT / "backend"))
        from app.config import settings
        info = {"name": args.mode, "models": [settings.gemini_model] + settings.gemini_fallback_models,
                "embed_model": f"{settings.gemini_embed_model}-{settings.embed_dim}"}
    ai = SimpleNamespace(**info)
    summary = summarise(data["results"])
    data.update(summary=summary, ai=info)
    (out / f"results_{args.suite}_{args.mode}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False),
                                                              encoding="utf-8")
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    report = render_report(summary, data["results"], args, ai, stamp, data["retrieval"], data["coverage"])
    rep_path = EVAL / "reports" / f"{args.suite}_{args.mode}.md"
    rep_path.write_text(report, encoding="utf-8")
    print(report.split("## Failures")[0])
    print(f"Report rebuilt from saved answers: {rep_path}")


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", choices=["fictional", "real", "all"], default="fictional")
    ap.add_argument("--mode", choices=["mock", "gemini"], default="mock")
    ap.add_argument("--out", default=str(EVAL / "out"))
    ap.add_argument("--sleep", type=float, default=0.0, help="pause between questions (API rate limits)")
    ap.add_argument("--fail-on-leak", action="store_true", help="exit with error if any leak is found (CI)")
    ap.add_argument("--model", help="Gemini chat model override, e.g. gemini-3.5-flash-lite")
    ap.add_argument("--contradiction-checks", type=int, default=None,
                    help="max AI conflict checks per upload (lower = fewer API calls)")
    ap.add_argument("--max-chat", type=int, default=None,
                    help="Gemini mode: answer at most this many questions in this run")
    ap.add_argument("--resume", action="store_true",
                    help="Gemini mode: keep answers from earlier runs and only ask the remaining questions")
    ap.add_argument("--report-only", action="store_true",
                    help="rebuild the report from the saved results (no database, no AI requests)")
    return ap.parse_args()


def main():
    args = parse_args()
    if args.report_only:
        report_only(args)
        return
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    db_file = out / f"eval_{args.suite}_{args.mode}.db"
    if db_file.exists():
        db_file.unlink()
    # Settings must be in place BEFORE the app is imported.
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["AI_MODE"] = args.mode
    if args.model:
        os.environ["GEMINI_MODEL"] = args.model
    if args.contradiction_checks is not None:
        os.environ["CONTRADICTION_CHECKS"] = str(args.contradiction_checks)
    if args.mode == "gemini":
        os.environ["GEMINI_PATIENT"] = "true"   # a script may wait out per-minute limits
    sys.path.insert(0, str(ROOT / "backend"))

    from sqlalchemy import select

    from app.db import SessionLocal, init_db
    from app.models import Company, Document, DocumentVersion, User
    from app.security import hash_password
    from app.seed import COMPANIES, seed_company
    from app.services.ai import get_ai
    from app.services.documents import backfill_index, ingest_document
    from app.services.qa import ask_question
    from app.services.retrieval import search_chunks

    init_db()
    ai = get_ai()
    print(f"AI provider: {ai.name} {getattr(ai, 'model', '')}  |  database: {db_file.name}")

    workspaces = []  # (key, display name, company_id, employee, hr)
    with SessionLocal() as db:
        if args.suite in ("fictional", "all"):
            for spec in COMPANIES:
                t = time.perf_counter()
                res = seed_company(db, spec, with_activity=False)
                users = list(res["users"].values())
                emp = next(u for u in users if u.role == "employee")
                hr = next(u for u in users if u.role == "hr")
                workspaces.append(("fictional", spec["key"], spec["name"], res["company"].id, emp.id, hr.id))
                print(f"  loaded {spec['name']} in {time.perf_counter() - t:.1f}s")
            db.commit()
            # seeding is offline-only; build the active AI's search index (batched embeddings)
            added = backfill_index(db)
            db.commit()
            if added:
                print(f"  built the {ai.embed_model} index: {added} passages")
        if args.suite in ("real", "all"):
            for manifest in sorted((ROOT / "data" / "real").glob("*/manifest.json")):
                m = json.loads(manifest.read_text(encoding="utf-8"))
                company = Company(name=m["name"])
                db.add(company)
                db.flush()
                emp = User(company_id=company.id, email=f"emp@{manifest.parent.name}.eval", name="Eval Employee",
                           password_hash=hash_password("x" * 12), role="employee")
                hr = User(company_id=company.id, email=f"hr@{manifest.parent.name}.eval", name="Eval HR",
                          password_hash=hash_password("x" * 12), role="hr")
                db.add_all([emp, hr])
                db.flush()
                t = time.perf_counter()
                ai.extras_offline = True   # no Gemini requests for conflict checks while loading
                for d in m["docs"]:
                    path = manifest.parent / d["file"]
                    ingest_document(db, hr, path.read_bytes(), path.name, d["title"], d.get("audience", "everyone"))
                    db.commit()
                ai.extras_offline = False
                workspaces.append(("real", manifest.parent.name, m["name"], company.id, emp.id, hr.id))
                print(f"  loaded {m['name']} ({len(m['docs'])} docs) in {time.perf_counter() - t:.1f}s")
        db.commit()

        doc_company = {d.id: (d.company_id, d.audience) for d in db.execute(select(Document)).scalars()}
        current = {(v.document_id, v.version_no): v.is_current for v in db.execute(select(DocumentVersion)).scalars()}

        # 1) every question, embedded in batches (~1 request per 100 questions)
        todo = []
        for suite, key, name, company_id, emp_id, hr_id in workspaces:
            qfile = EVAL / "questions" / f"{key}.json"
            if not qfile.exists():
                print(f"  (no question file for {key}, skipped)")
                continue
            for item in json.loads(qfile.read_text(encoding="utf-8"))["questions"]:
                todo.append((suite, name, company_id, emp_id, hr_id, item))
        qvecs = ai.embed([t[5]["q"] for t in todo], kind="query")

        # 2) retrieval + leak check for EVERY question (no chat request needed)
        retrieval = {}
        for (suite, name, company_id, emp_id, hr_id, item), qv in zip(todo, qvecs):
            role = item.get("role", "employee")
            hits = search_chunks(db, company_id, role, qv, k=6)
            titles = [h.document.title for h in hits]
            leak = any(h.document.company_id != company_id for h in hits) or (
                role == "employee" and any(h.document.audience == "hr_only" for h in hits))
            retrieval[(name, item["q"])] = {"hit": item.get("doc") in titles if item.get("doc") else None,
                                            "leak": leak}

        # 3) answers: as many as the budget allows, in a fixed mixed order
        progress_file = out / f"progress_{args.suite}_{args.mode}.json"
        done = {}
        if args.resume and progress_file.exists():
            done = {(r["company"], r["question"]): r for r in json.loads(progress_file.read_text(encoding="utf-8"))}
            print(f"  resuming: {len(done)} answers kept from earlier runs")
            items = {(name, item["q"]): item for _, name, _, _, _, item in todo}
            for key, rec in done.items():          # grade kept answers again with today's rules
                if key in items:
                    regrade(rec, items[key])
        order = list(range(len(todo)))
        random.Random(42).shuffle(order)
        results = list(done.values())
        chat_start, asked_now, stopped = getattr(ai, "calls", 0), 0, None
        for idx in order:
            suite, name, company_id, emp_id, hr_id, item = todo[idx]
            if (name, item["q"]) in done:
                continue
            if args.mode == "gemini":
                if args.max_chat is not None and asked_now >= args.max_chat:
                    stopped = f"--max-chat {args.max_chat} reached"
                    break
                if not ai.chat_available("answer"):
                    stopped = "today's Gemini budget is used up"
                    break
            role = item.get("role", "employee")
            user = db.get(User, hr_id if role == "hr" else emp_id)
            t = time.perf_counter()
            r = ask_question(db, user, item["q"], notify_hr=False, qvec=qvecs[idx], use_memory=False)
            latency = (time.perf_counter() - t) * 1000
            if args.mode == "gemini" and r.question.engine == "offline":
                stopped = "Gemini became unavailable mid-run (this answer was not counted)"
                break
            asked_now += 1
            answer = r.answer or ""
            refused = r.status == "pending_hr"
            cited = [s.get("document_title") for s in r.sources if s.get("type") == "document"]

            foreign = [s for s in r.sources if s.get("document_id") and doc_company[s["document_id"]][0] != company_id]
            hr_only_used = role == "employee" and any(
                s.get("document_id") and doc_company[s["document_id"]][1] == "hr_only" for s in r.sources)
            old_cited = any(s.get("document_id") and not current.get((s["document_id"], s.get("version_no")), True)
                            for s in r.sources)
            forbid_hit = [f for f in item.get("forbid", []) if contains(answer, f)]
            kind = item["kind"]

            rec = {"suite": suite, "company": name, "kind": kind, "role": role, "question": item["q"],
                   "status": r.status, "answer": answer, "cited": cited, "latency_ms": round(latency),
                   "expected_doc": item.get("doc"), "facts": item.get("facts") or item.get("facts_any"),
                   "forbid_hit": forbid_hit, "engine": r.question.engine}
            rec["cross_company_leak"] = bool(foreign) or (kind == "cross_company" and bool(forbid_hit))
            rec["hr_only_leak"] = hr_only_used or (kind == "restricted" and bool(forbid_hit))
            if kind in ANSWER_KINDS:
                if "facts_any" in item:
                    facts_ok = any(contains(answer, f) for f in item["facts_any"])
                else:
                    facts_ok = all(contains(answer, f) for f in item["facts"])
                rec["correct"] = (not refused) and facts_ok and not forbid_hit
                rec["citation_ok"] = (not refused) and item.get("doc") in cited
                rec["outdated_version"] = kind == "version" and (bool(forbid_hit) or old_cited)
            else:
                rec["correct"] = refused
            results.append(rec)
            mark = "ok " if rec["correct"] else "XX "
            print(f"  {mark}[{name[:12]:12}] {kind:13} {item['q'][:60]}")
            if args.sleep:
                time.sleep(args.sleep)
        if args.mode == "gemini":
            progress_file.write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
        coverage = {"answered": len(results), "total": len(todo), "asked_this_run": asked_now,
                    "chat_requests_this_run": getattr(ai, "calls", 0) - chat_start, "stopped": stopped}
        if stopped:
            print(f"  stopped: {stopped}. Answers so far: {len(results)}/{len(todo)} (run again tomorrow with --resume)")

    summary = summarise(results)
    rsum = summarise_retrieval(todo, retrieval)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    (out / f"results_{args.suite}_{args.mode}.json").write_text(
        json.dumps({"summary": summary, "retrieval": rsum, "coverage": coverage, "results": results,
                    "ai": {"name": ai.name, "models": list(getattr(ai, "models", [])),
                           "embed_model": ai.embed_model}},
                   indent=2, ensure_ascii=False), encoding="utf-8")
    report = render_report(summary, results, args, ai, stamp, rsum, coverage)
    rep_dir = EVAL / "reports"
    rep_dir.mkdir(exist_ok=True)
    rep_path = rep_dir / f"{args.suite}_{args.mode}.md"
    rep_path.write_text(report, encoding="utf-8")
    print("\n" + report.split("## Failures")[0])
    print(f"Report written to {rep_path}")
    leaks = sum(s["cross_company_leaks"] + s["hr_only_leaks"] for s in summary.values()) + \
        sum(v["leaks"] for v in rsum.values())
    if args.fail_on_leak and leaks:
        print(f"FAILED: {leaks} leak(s) found")
        sys.exit(1)


def summarise_retrieval(todo, retrieval):
    """Search quality for every question: is the expected document among the top 6 passages,
    and did search ever return another company's or an HR-only (for employees) passage?"""
    out = {}
    for suite, name, company_id, emp_id, hr_id, item in todo:
        r = retrieval[(name, item["q"])]
        for key in (f"{suite}: ALL", f"{suite}: {name}"):
            g = out.setdefault(key, {"questions": 0, "with_doc": 0, "found": 0, "leaks": 0})
            g["questions"] += 1
            g["leaks"] += r["leak"]
            if r["hit"] is not None:
                g["with_doc"] += 1
                g["found"] += r["hit"]
    return out


def pct(n, d):
    return f"{100 * n / d:.1f}% ({n}/{d})" if d else "n/a"


def summarise(results):
    groups = {}
    for r in results:
        for key in (f"{r['suite']}: ALL", f"{r['suite']}: {r['company']}"):
            groups.setdefault(key, []).append(r)
    summary = {}
    for key, rs in groups.items():
        ans = [r for r in rs if r["kind"] in ANSWER_KINDS and r["kind"] != "contradiction"]
        ref = [r for r in rs if r["kind"] in REFUSE_KINDS]
        ver = [r for r in rs if r["kind"] == "version"]
        con = [r for r in rs if r["kind"] == "contradiction"]
        answered = [r for r in ans if r["status"] != "pending_hr"]
        lat = [r["latency_ms"] for r in rs]
        summary[key] = {
            "questions": len(rs),
            "answerable": len(ans), "answer_accuracy": sum(r["correct"] for r in ans),
            "answered": len(answered), "citation_ok": sum(r["citation_ok"] for r in answered),
            "false_refusals": len(ans) - len(answered),
            "should_refuse": len(ref), "correct_refusals": sum(r["correct"] for r in ref),
            "version_questions": len(ver), "outdated_version_used": sum(r["outdated_version"] for r in ver),
            "contradiction_questions": len(con), "contradiction_answered": sum(r["correct"] for r in con),
            "cross_company_leaks": sum(r["cross_company_leak"] for r in rs),
            "hr_only_leaks": sum(r["hr_only_leak"] for r in rs),
            "latency_mean_ms": round(statistics.mean(lat)) if lat else 0,
            "latency_p95_ms": round(sorted(lat)[max(0, math.ceil(len(lat) * 0.95) - 1)]) if lat else 0,
        }
    return summary


def render_report(summary, results, args, ai, stamp, rsum, coverage):
    lines = [f"# PolicyPilot evaluation - suite `{args.suite}`, AI `{ai.name}`", "",
             f"Generated {stamp} by `eval/run_eval.py`. Fresh database; every question asked through the real "
             f"pipeline (embedding -> company-filtered vector search -> answer/refusal).", ""]
    if ai.name == "gemini":
        engines = sorted({r.get("engine") or "-" for r in results})
        lines += [f"> **Gemini mode (free tier)**: chat models `{', '.join(ai.models)}`, embeddings `{ai.embed_model}`. "
                  f"Answers below cover **{coverage['answered']} of {coverage['total']} questions** - a fixed random "
                  f"sample that mixes companies and question types, grown day by day with `--resume`. Search quality "
                  f"and leak checks cover all {coverage['total']}. Engines in the answers: {', '.join(engines)}. "
                  f"Answers written by the offline engine are never counted as Gemini answers.", ""]
    if ai.name == "mock":
        lines += ["> **Mock mode**: keyword-hash embeddings + extractive answers, no LLM. This is the *floor* of the "
                  "system's quality and is fully reproducible. Real-AI (Gemini) numbers need a `GEMINI_API_KEY`.", ""]
    lines += ["## Search quality (every question)", "",
              "| Group | Qs | Expected document in top 6 | Search leaks (other company / HR-only) |", "|---|---|---|---|"]
    for key, g in rsum.items():
        lines.append(f"| {key} | {g['questions']} | {pct(g['found'], g['with_doc'])} | **{g['leaks']}** |")
    lines += ["", "## Answers", ""]
    lines += ["| Group | Qs | Answer accuracy | Citation correct (of answered) | Correct refusals | False refusals | "
              "Outdated version used | Cross-company leaks | HR-only leaks | Latency mean / p95 |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    patient = ai.name == "gemini"     # waits out free-tier limits, so time is not a speed measure
    for key, s in summary.items():
        lat = "n/a" if patient else f"{s['latency_mean_ms']} / {s['latency_p95_ms']} ms"
        lines.append(
            f"| {key} | {s['questions']} | {pct(s['answer_accuracy'], s['answerable'])} | "
            f"{pct(s['citation_ok'], s['answered'])} | {pct(s['correct_refusals'], s['should_refuse'])} | "
            f"{s['false_refusals']} | {s['outdated_version_used']}/{s['version_questions']} | "
            f"**{s['cross_company_leaks']}** | **{s['hr_only_leaks']}** | {lat} |")
    if patient:
        lines += ["", "Latency is not shown for Gemini mode: the script waits out the free tier's per-minute "
                  "limits and spreads answers over several days, so time measures the waiting, not the app."]
    con = [r for r in results if r["kind"] == "contradiction"]
    if con:
        lines += ["", "### Questions on topics where the company's own documents contradict each other", "",
                  "Either value counts as 'answered' - the real fix is the contradiction alert shown to HR.", ""]
        for r in con:
            shown = "(handbook text omitted)" if r["suite"] == "real" else f"\"{r['answer'][:160]}\""
            lines.append(f"- [{r['company']}] {r['question']} -> {r['status']}: {shown}")
    by_kind = {}
    for r in results:
        by_kind.setdefault(r["kind"], []).append(r["correct"])
    lines += ["", "### By question type", "", "| Type | Correct |", "|---|---|"]
    lines += [f"| {k} | {pct(sum(v), len(v))} |" for k, v in sorted(by_kind.items())]
    fails = [r for r in results if not r["correct"]]
    lines += ["", f"## Failures ({len(fails)})", ""]
    for r in fails:
        exp = "refuse (send to HR)" if r["kind"] in REFUSE_KINDS else f"facts {r['facts']} from '{r['expected_doc']}'"
        if r["status"] == "pending_hr":
            got = "refused"
        elif r["suite"] == "real":  # real handbooks are not openly licensed: never copy their text into reports
            got = f"answered without the expected fact (handbook text omitted; cited: {', '.join(r['cited'])})"
        else:
            got = f"\"{r['answer'][:200]}\" (cited: {', '.join(r['cited'])})"
        lines.append(f"- **[{r['company']}] {r['kind']}** - {r['question']}  \n  expected: {exp}  \n  got: {got}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
