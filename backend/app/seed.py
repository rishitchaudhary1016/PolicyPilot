"""Demo data: three fictional companies with users and documents.

    python -m app.seed            (from backend/)  -> seeds if the database is empty
    python -m app.seed --reset    -> wipes all tables first (local use only!)

All demo users share the password below. Never use demo accounts in a real deployment.
"""
from __future__ import annotations

import argparse
import logging
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import ROOT_DIR
from .db import Base, SessionLocal, engine, init_db
from .models import Company, Document, Question, User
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
        "activity": [
            ("Priya Nair", "Is there a work from home allowance for internet bills?"),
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
        "activity": [
            ("Dev Patil", "Is there a company car lease scheme?"),
            ("Rohan Gupta", "Do we have a car lease policy?"),
        ],
        "hr_answers": [],
    },
    {
        "key": "carepoint", "name": "CarePoint Hospitals", "domain": "carepoint.demo",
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
        "activity": [
            ("Divya Krishnan", "Is there a cab facility for night shift staff?"),
            ("Fatima Sheikh", "Do night shift nurses get a cab home?"),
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


def seed_company(db: Session, spec: dict, with_activity: bool = True) -> dict:
    company = Company(name=spec["name"])
    db.add(company)
    db.flush()
    users = {}
    for name, role in spec["people"]:
        u = User(company_id=company.id, email=email_for(name, spec["domain"]), name=name,
                 password_hash=hash_password(DEMO_PASSWORD), role=role)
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
            ask_question(db, users[name], text)
        for qtext, answer in spec.get("hr_answers", []):
            q = db.execute(select(Question).where(Question.company_id == company.id, Question.text == qtext)).scalar_one()
            from .routers.questions import AnswerBatch, AnswerItem, answer_questions

            answer_questions(AnswerBatch(answers=[AnswerItem(question_ids=[q.id], answer=answer)]), hr, db)
    db.commit()
    return {"company": company, "users": users}


def seed_all(db: Session, with_activity: bool = True) -> None:
    for spec in COMPANIES:
        seed_company(db, spec, with_activity)
        log.info("Seeded %s", spec["name"])


def seed_if_empty(db: Session) -> bool:
    if db.scalar(select(func.count()).select_from(Company)):
        return False
    seed_all(db)
    return True


def demo_accounts_present(db: Session) -> list[dict]:
    out = []
    for spec in COMPANIES:
        for name, role in spec["people"]:
            email = email_for(name, spec["domain"])
            u = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
            if u is not None and u.is_active:
                out.append({"company": spec["name"], "name": name, "role": role, "email": email})
    return out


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
            print("Demo data created. Password for every demo account:", DEMO_PASSWORD)
        else:
            print("Database already has data - nothing to do (use --reset to start over).")
