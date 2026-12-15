"""PolicyPilot evaluation.

Builds a FRESH database, loads each company's documents into its own
workspace, asks every question in eval/questions/ as an employee (or HR), and
scores the answers. Nothing is mocked except (optionally) the AI itself.

    python eval/run_eval.py --suite fictional --mode mock
    python eval/run_eval.py --suite fictional --mode gemini --sleep 4     (needs GEMINI_API_KEY)
    python eval/run_eval.py --suite real --mode mock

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
import os
import re
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "eval"

ANSWER_KINDS = {"fact", "version", "restricted_hr", "contradiction"}
REFUSE_KINDS = {"restricted", "unanswerable", "cross_company"}


def norm(s: str) -> str:
    s = s.lower().replace("₹", " ").replace("inr", " ").replace("rs.", " ")
    s = re.sub(r"(?<=\d),(?=\d)", "", s)       # 25,000 -> 25000
    return re.sub(r"\s+", " ", s)


def contains(answer: str, fact: str) -> bool:
    a, f = norm(answer), norm(fact)
    if re.fullmatch(r"[\d.]+", f):              # bare number: must not be part of a bigger number
        return re.search(rf"(?<![\d.]){re.escape(f)}(?![\d]|\.\d)", a) is not None
    return f in a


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
    return ap.parse_args()


def main():
    args = parse_args()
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
    sys.path.insert(0, str(ROOT / "backend"))

    from sqlalchemy import select

    from app.db import SessionLocal, init_db
    from app.models import Company, Document, DocumentVersion, User
    from app.security import hash_password
    from app.seed import COMPANIES, seed_company
    from app.services.ai import get_ai
    from app.services.documents import ingest_document
    from app.services.qa import ask_question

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
                for d in m["docs"]:
                    path = manifest.parent / d["file"]
                    ingest_document(db, hr, path.read_bytes(), path.name, d["title"], d.get("audience", "everyone"))
                    db.commit()
                workspaces.append(("real", manifest.parent.name, m["name"], company.id, emp.id, hr.id))
                print(f"  loaded {m['name']} ({len(m['docs'])} docs) in {time.perf_counter() - t:.1f}s")
        db.commit()

        doc_company = {d.id: (d.company_id, d.audience) for d in db.execute(select(Document)).scalars()}
        current = {(v.document_id, v.version_no): v.is_current for v in db.execute(select(DocumentVersion)).scalars()}

        results = []
        for suite, key, name, company_id, emp_id, hr_id in workspaces:
            qfile = EVAL / "questions" / f"{key}.json"
            if not qfile.exists():
                print(f"  (no question file for {key}, skipped)")
                continue
            questions = json.loads(qfile.read_text(encoding="utf-8"))["questions"]
            for i, item in enumerate(questions):
                role = item.get("role", "employee")
                user = db.get(User, hr_id if role == "hr" else emp_id)
                t = time.perf_counter()
                r = ask_question(db, user, item["q"], notify_hr=False)
                latency = (time.perf_counter() - t) * 1000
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
                       "forbid_hit": forbid_hit}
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

    summary = summarise(results)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    (out / f"results_{args.suite}_{args.mode}.json").write_text(
        json.dumps({"summary": summary, "results": results}, indent=2, ensure_ascii=False), encoding="utf-8")
    report = render_report(summary, results, args, ai, stamp)
    rep_dir = EVAL / "reports"
    rep_dir.mkdir(exist_ok=True)
    rep_path = rep_dir / f"{args.suite}_{args.mode}.md"
    rep_path.write_text(report, encoding="utf-8")
    print("\n" + report.split("## Failures")[0])
    print(f"Report written to {rep_path}")
    leaks = sum(s["cross_company_leaks"] + s["hr_only_leaks"] for s in summary.values())
    if args.fail_on_leak and leaks:
        print(f"FAILED: {leaks} leak(s) found")
        sys.exit(1)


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
            "latency_p95_ms": round(sorted(lat)[max(0, int(len(lat) * 0.95) - 1)]) if lat else 0,
        }
    return summary


def render_report(summary, results, args, ai, stamp):
    lines = [f"# PolicyPilot evaluation - suite `{args.suite}`, AI `{ai.name}`", "",
             f"Generated {stamp} by `eval/run_eval.py`. Fresh database; every question asked through the real "
             f"pipeline (embedding -> company-filtered vector search -> answer/refusal).", ""]
    if ai.name == "gemini":
        lines += [f"> **Gemini mode**: chat model `{ai.model}`, embeddings `{ai.embed_model}`. "
                  f"API calls made: {ai.calls}. Calls that failed and fell back to the mock: "
                  f"**{ai.fallback_count}** (if this is not 0, some answers below were not written by Gemini).", ""]
    if ai.name == "mock":
        lines += ["> **Mock mode**: keyword-hash embeddings + extractive answers, no LLM. This is the *floor* of the "
                  "system's quality and is fully reproducible. Real-AI (Gemini) numbers need a `GEMINI_API_KEY`.", ""]
    lines += ["| Group | Qs | Answer accuracy | Citation correct (of answered) | Correct refusals | False refusals | "
              "Outdated version used | Cross-company leaks | HR-only leaks | Latency mean / p95 |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for key, s in summary.items():
        lines.append(
            f"| {key} | {s['questions']} | {pct(s['answer_accuracy'], s['answerable'])} | "
            f"{pct(s['citation_ok'], s['answered'])} | {pct(s['correct_refusals'], s['should_refuse'])} | "
            f"{s['false_refusals']} | {s['outdated_version_used']}/{s['version_questions']} | "
            f"**{s['cross_company_leaks']}** | **{s['hr_only_leaks']}** | {s['latency_mean_ms']} / {s['latency_p95_ms']} ms |")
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
