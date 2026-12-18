"""Demo data: three fictional companies with users, documents and guided sample questions.

    python -m app.seed            (from backend/)  -> seeds if the database is empty
    python -m app.seed --reset    -> wipes all tables first (local use only!)

The seeded companies are TEMPLATES for the live demo: they are locked (nobody can log in to
them) and every visitor gets a private copy instead (services/sandbox.py). Seeding spends no
Gemini chat requests: conflict checks, change summaries and the sample activity use the
offline engine; only the document embeddings use Gemini (a few batched requests).
"""
from __future__ import annotations

import argparse
import logging
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import ROOT_DIR
from .db import Base, SessionLocal, engine, init_db
from .services.ai import offline_ai, using_ai
from .models import Company, Document, DocumentVersion, Question, User
from .security import hash_password
from .services.documents import ingest_document
from .services.qa import ask_question

log = logging.getLogger("policypilot.seed")
DEMO_PASSWORD = "demo1234"
DATA = ROOT_DIR / "data" / "companies"

# (file, title, audience, new_version_of)
COMPANIES = [
    {
        "key": "infosphere", "name": "Infosphere Technologies", "domain": "infosphere.demo",
        "tagline": "IT services company. Its Leave Policy changed from v1 to v2, it has a PDF and a Word "
                   "document, and salary bands are in an HR-only file.",
        "people": [("Asha Menon", "owner"), ("Rahul Verma", "hr"), ("Priya Nair", "employee"),
                   ("Arjun Rao", "employee"), ("Sneha Iyer", "employee")],
        "docs": [
            ("leave_policy_v1.md", "Leave Policy", "everyone", None),
            ("employee_handbook.md", "Employee Handbook", "everyone", None),
            ("it_security_guide.pdf", "IT Security Guide", "everyone", None),
            ("hybrid_work_policy.md", "Hybrid Work Policy", "everyone", None),
            ("compensation_bands_hr_only.md", "Compensation Bands and Appraisal Guidelines", "hr_only", None),
            ("travel_expense_policy.docx", "Travel and Expense Policy", "everyone", None),
            ("leave_policy_v2.md", "Leave Policy", None, "Leave Policy"),
        ],
        "samples": {
            "employee": [
                {"q": "How many days of earned leave do I get per year?",
                 "shows": "Version control: answered from Leave Policy v2 (21 days). v1 said 18 - old versions are never used."},
                {"q": "Which VPN do I use when working outside the office?",
                 "shows": "Answer found inside a PDF, with the page and section cited."},
                {"q": "What is the hotel limit per night in metro cities?",
                 "shows": "Answer found inside a Word document."},
                {"q": "How many days per week can I work from home?",
                 "shows": "A normal policy question with a citation."},
                {"q": "What is the salary range for band B2?",
                 "shows": "Access control: the answer exists, but only in an HR-only document, so an employee "
                          "never sees it. The question goes to HR instead."},
                {"q": "Is there a work from home allowance for internet bills?",
                 "shows": "Not in any document: sent to HR. Then switch to HR, answer it, switch back.", "loop": True},
            ],
            "hr": [
                {"q": "What is the salary range for band B2?",
                 "shows": "HR can see the HR-only document, so HR gets the answer that employees cannot."},
            ],
        },
        "activity": [
            ("Arjun Rao", "Do we get any WFH allowance for internet?"),
            ("Sneha Iyer", "Can I get reimbursed for a gym membership?"),
            ("Arjun Rao", "Can I bring my dog to the office?"),
        ],
        "hr_answers": [("Can I bring my dog to the office?",
                        "Pets are not allowed in Infosphere offices. Certified service animals are welcome - "
                        "please inform Facilities in advance.")],
    },
    {
        "key": "nimbuscart", "name": "NimbusCart", "domain": "nimbuscart.demo",
        "tagline": "E-commerce startup. Its Expense Policy changed (v2 is a Word file), stock options are in "
                   "an HR-only file, and two documents disagree about the remote work allowance.",
        "people": [("Kabir Shah", "owner"), ("Meera Joshi", "hr"), ("Dev Patil", "employee"),
                   ("Ananya Kulkarni", "employee"), ("Rohan Gupta", "employee")],
        "docs": [
            ("people_handbook.md", "People Handbook", "everyone", None),
            ("remote_work_policy.md", "Remote Work Policy", "everyone", None),
            ("it_devices_policy.md", "IT and Devices Policy", "everyone", None),
            ("esop_guidelines_hr_only.md", "ESOP Plan Guidelines", "hr_only", None),
            ("code_of_conduct.md", "Code of Conduct", "everyone", None),
            ("expense_policy_v1.md", "Expense Policy", "everyone", None),
            ("expense_policy_v2.docx", "Expense Policy", None, "Expense Policy"),
        ],
        "samples": {
            "employee": [
                {"q": "How many days of paid time off do I get per year?",
                 "shows": "A normal policy question with a citation."},
                {"q": "What is the daily limit for meals when travelling for work?",
                 "shows": "Version control: answered from Expense Policy v2 (a Word file), never from v1."},
                {"q": "Which password manager should I use?",
                 "shows": "Answer from the IT and Devices Policy."},
                {"q": "Is there a one-time home office setup allowance?",
                 "shows": "Answer from the Remote Work Policy."},
                {"q": "What is the ESOP vesting schedule?",
                 "shows": "Access control: stock option rules are HR-only, so the question goes to HR."},
                {"q": "Is there a company car lease scheme?",
                 "shows": "Not in any document: sent to HR. Then switch to HR, answer it, switch back.", "loop": True},
            ],
            "hr": [
                {"q": "What is the vesting schedule for stock options?",
                 "shows": "HR can see the HR-only ESOP guidelines."},
            ],
        },
        "activity": [
            ("Rohan Gupta", "Do we have a car lease policy?"),
        ],
        "hr_answers": [],
    },
    {
        "key": "carepoint", "name": "CarePoint Hospitals", "domain": "carepoint.demo",
        "tagline": "Hospital chain. Its Shift and Roster Policy changed, the Infection Control SOP is a PDF, "
                   "and the disciplinary procedure is HR-only.",
        "people": [("Lakshmi Sundaram", "owner"), ("Vikram Raghavan", "hr"), ("Divya Krishnan", "employee"),
                   ("Suresh Babu", "employee"), ("Fatima Sheikh", "employee")],
        "docs": [
            ("leave_attendance_policy.md", "Leave and Attendance Policy", "everyone", None),
            ("shift_roster_policy_v1.md", "Shift and Roster Policy", "everyone", None),
            ("infection_control_sop.pdf", "Infection Control SOP", "everyone", None),
            ("staff_handbook.md", "Staff Handbook", "everyone", None),
            ("disciplinary_procedure_hr_only.md", "Disciplinary Procedure", "hr_only", None),
            ("shift_roster_policy_v2.md", "Shift and Roster Policy", None, "Shift and Roster Policy"),
        ],
        "samples": {
            "employee": [
                {"q": "How much is the night shift allowance?",
                 "shows": "Version control: answered from Shift and Roster Policy v2, never from v1."},
                {"q": "Which bin is used for sharps waste?",
                 "shows": "Answer found inside a PDF (the Infection Control SOP)."},
                {"q": "How many days of earned leave do staff get?",
                 "shows": "A normal policy question with a citation."},
                {"q": "Is there a subsidy on meals in the staff cafeteria?",
                 "shows": "Answer from the Staff Handbook."},
                {"q": "How many days do I have to reply to a show-cause notice?",
                 "shows": "Access control: the disciplinary procedure is HR-only, so the question goes to HR."},
                {"q": "Can I bring my child to work?",
                 "shows": "Not in any document: sent to HR. Then switch to HR, answer it, switch back.", "loop": True},
            ],
            "hr": [
                {"q": "How long does a written warning stay on record?",
                 "shows": "HR can see the HR-only disciplinary procedure."},
            ],
        },
        "activity": [
            ("Fatima Sheikh", "Is there a creche facility for staff children?"),
        ],
        "hr_answers": [],
    },
]


def email_for(name: str, domain: str) -> str:
    return f"{name.split()[0].lower()}@{domain}"


def _file_bytes(company_key: str, filename: str) -> tuple[bytes, str]:
    path = DATA / company_key / filename
    if not path.exists() and path.suffix in (".pdf", ".docx"):
        path = path.with_suffix(".md")  # samples not built yet -> fall back to markdown
    return path.read_bytes(), path.name


def seed_company(db: Session, spec: dict, with_activity: bool = True, as_template: bool = False) -> dict:
    """Seeding runs entirely on the free offline engine: zero Gemini requests, so a first start can
    never fail because of a rate limit. The Gemini search index is added afterwards by
    `backfill_index` (best effort; until then questions use the offline index)."""
    with using_ai(offline_ai()):
        return _seed_company(db, spec, with_activity, as_template)


def _seed_company(db: Session, spec: dict, with_activity: bool, as_template: bool) -> dict:
    company = Company(name=spec["name"], template_key=spec["key"], is_template=False,
                      sample_questions=spec.get("samples"))
    db.add(company)
    db.flush()
    users = {}
    for name, role in spec["people"]:
        u = User(company_id=company.id, email=email_for(name, spec["domain"]), name=name,
                 password_hash=hash_password(DEMO_PASSWORD), role=role,
                 is_active=not as_template)  # templates are locked: visitors get private copies
        db.add(u)
        users[name] = u
    db.flush()
    hr = next(u for u in users.values() if u.role == "hr")
    titles: dict[str, int] = {}
    for filename, title, audience, version_of in spec["docs"]:
        data, real_name = _file_bytes(spec["key"], filename)
        res = ingest_document(db, hr, data, real_name, title if not version_of else "", audience,
                              titles.get(version_of) if version_of else None)
        titles[res.document.title] = res.document.id
        db.commit()
    if with_activity:
        for name, text in spec.get("activity", []):
            ask_question(db, users[name], text, use_memory=False, answerer=offline_ai())
        for qtext, answer in spec.get("hr_answers", []):
            q = db.execute(select(Question).where(Question.company_id == company.id, Question.text == qtext)).scalar_one()
            from .routers.questions import AnswerBatch, AnswerItem, answer_questions

            answer_questions(AnswerBatch(answers=[AnswerItem(question_ids=[q.id], answer=answer)]), hr, db)
    company.is_template = as_template   # only now: a half-made template is never shown to visitors
    db.commit()
    return {"company": company, "users": users}


def seed_all(db: Session, with_activity: bool = True) -> None:
    for spec in COMPANIES:
        seed_company(db, spec, with_activity, as_template=True)
        log.info("Seeded %s", spec["name"])


def _template_complete(db: Session, company: Company, spec: dict) -> bool:
    versions = db.scalar(select(func.count()).select_from(DocumentVersion)
                         .where(DocumentVersion.company_id == company.id)) or 0
    asked = db.scalar(select(func.count()).select_from(Question).where(Question.company_id == company.id)) or 0
    return company.is_template and versions == len(spec["docs"]) and asked >= len(spec.get("activity", []))


def seed_missing(db: Session) -> list[str]:
    """Create every demo company that is missing or was left half-made (for example when the
    server was restarted in the middle of a first start). Safe to run on every start."""
    from .services.sandbox import delete_companies

    made = []
    for spec in COMPANIES:
        rows = list(db.execute(select(Company).where(Company.template_key == spec["key"],
                                                     Company.is_sandbox.is_(False))).scalars())
        if any(_template_complete(db, c, spec) for c in rows):
            continue
        if rows:
            log.warning("Demo company %s was incomplete; creating it again", spec["name"])
            delete_companies(db, [c.id for c in rows])
            db.commit()
        seed_company(db, spec, with_activity=True, as_template=True)
        log.info("Seeded %s", spec["name"])
        made.append(spec["name"])
    return made


def seed_if_empty(db: Session) -> bool:
    return bool(seed_missing(db))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="delete ALL data first")
    ap.add_argument("--no-activity", action="store_true", help="documents only, no sample questions")
    args = ap.parse_args()
    if args.reset:
        Base.metadata.drop_all(engine)
    init_db()
    with SessionLocal() as s:
        if args.reset or not s.scalar(select(func.count()).select_from(Company)):
            seed_all(s, with_activity=not args.no_activity)
            print("Demo companies created. Open the app and use 'Try the live demo' on the login page.")
        else:
            print("Database already has data - nothing to do (use --reset to start over).")
