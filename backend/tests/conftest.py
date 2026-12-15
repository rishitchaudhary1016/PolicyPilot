"""Shared test setup.

Tests run against SQLite by default (no setup needed). In GitHub Actions they
run a second time against real PostgreSQL + pgvector by setting DATABASE_URL.
AI is always the deterministic mock, so tests never need an API key or internet.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("DATABASE_URL", f"sqlite:///{Path(tempfile.gettempdir()) / 'policypilot_test.db'}")
os.environ["AI_MODE"] = "mock"
os.environ["SEED_DEMO"] = "false"
os.environ["JWT_SECRET"] = "test-secret-that-is-long-enough-for-hs256"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.ai import MockProvider, set_ai  # noqa: E402

PASSWORD = "password123"


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    init_db()
    set_ai(MockProvider())
    with TestClient(app) as c:
        yield c


# ------------------------------------------------------------------ helpers
class Company:
    """A test company with an owner, an HR person and two employees."""

    def __init__(self, client: TestClient, name: str):
        self.client = client
        slug = name.lower().replace(" ", "")
        self.owner = self._auth(client.post("/api/auth/signup", json={
            "company_name": name, "name": f"{name} Owner", "email": f"owner@{slug}.com", "password": PASSWORD}))
        self.hr = self.join("hr", f"hr@{slug}.com", f"{name} HR")
        self.emp = self.join("employee", f"emp1@{slug}.com", f"{name} Employee One")
        self.emp2 = self.join("employee", f"emp2@{slug}.com", f"{name} Employee Two")

    @staticmethod
    def _auth(resp) -> dict:
        assert resp.status_code == 200, resp.text
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    def join(self, role: str, email: str, name: str) -> dict:
        inv = self.client.post("/api/team/invites", json={"role": role}, headers=self.owner)
        assert inv.status_code == 200, inv.text
        return self._auth(self.client.post("/api/auth/join", json={
            "token": inv.json()["token"], "name": name, "email": email, "password": PASSWORD}))

    def upload(self, filename: str, text: str | bytes, title: str = "", audience: str | None = None,
               document_id: int | None = None, who: dict | None = None):
        data = {"title": title}
        if audience:
            data["audience"] = audience
        if document_id is not None:
            data["document_id"] = str(document_id)
        content = text.encode() if isinstance(text, str) else text
        return self.client.post("/api/documents", data=data, files={"file": (filename, content)},
                                headers=who or self.hr)

    def ask(self, question: str, who: dict | None = None) -> dict:
        r = self.client.post("/api/ask", json={"question": question}, headers=who or self.emp)
        assert r.status_code == 200, r.text
        return r.json()


@pytest.fixture()
def make_company(client):
    return lambda name: Company(client, name)


LEAVE_A = """# Leave Policy
## Earned Leave
Employees are entitled to 21 days of earned leave per calendar year.
## Sick Leave
Employees get 12 days of sick leave per year. A medical certificate is needed after 2 days.
"""

LEAVE_B = """# Leave Policy
## Earned Leave
Employees are entitled to 30 days of earned leave per calendar year.
## Sick Leave
Employees get 7 days of sick leave per year.
"""
