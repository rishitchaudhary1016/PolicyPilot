"""Sign-up, login, invites and role permissions."""
from conftest import PASSWORD


def test_signup_login_me(client):
    r = client.post("/api/auth/signup", json={"company_name": "Gamma", "name": "G Owner",
                                              "email": "g@gamma.com", "password": PASSWORD})
    assert r.status_code == 200 and r.json()["user"]["role"] == "owner"
    bad = client.post("/api/auth/login", json={"email": "g@gamma.com", "password": "wrong-password"})
    assert bad.status_code == 401
    ok = client.post("/api/auth/login", json={"email": "G@Gamma.com", "password": PASSWORD})
    assert ok.status_code == 200
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {ok.json()['access_token']}"})
    assert me.json()["company_name"] == "Gamma"


def test_duplicate_email_and_weak_password(client):
    body = {"company_name": "Gamma", "name": "G", "email": "g@gamma.com", "password": PASSWORD}
    assert client.post("/api/auth/signup", json=body).status_code == 200
    assert client.post("/api/auth/signup", json=body).status_code == 409
    assert client.post("/api/auth/signup", json={**body, "email": "x@gamma.com", "password": "short"}).status_code == 422


def test_requests_without_or_with_bad_token_rejected(client):
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/documents", headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_role_permissions(make_company):
    a = make_company("Alpha Corp")
    c = a.client
    # employees cannot upload, see the inbox, reports, members or create invites
    assert a.upload("x.md", "# T\nSome text here.", "T", who=a.emp).status_code == 403
    for path in ("/api/inbox", "/api/reports/missing", "/api/reports/overview", "/api/team/members",
                 "/api/contradictions", "/api/saved-answers"):
        assert c.get(path, headers=a.emp).status_code == 403, path
    assert c.post("/api/team/invites", json={"role": "employee"}, headers=a.emp).status_code == 403
    # HR can invite employees but not HR
    assert c.post("/api/team/invites", json={"role": "employee"}, headers=a.hr).status_code == 200
    assert c.post("/api/team/invites", json={"role": "hr"}, headers=a.hr).status_code == 403
    # only the owner changes roles
    emp_id = next(m for m in c.get("/api/team/members", headers=a.hr).json() if m["role"] == "employee")["id"]
    assert c.patch(f"/api/team/members/{emp_id}", json={"role": "hr"}, headers=a.hr).status_code == 403
    assert c.patch(f"/api/team/members/{emp_id}", json={"role": "hr"}, headers=a.owner).status_code == 200


def test_invite_rules(make_company):
    a = make_company("Alpha Corp")
    c = a.client
    inv = c.post("/api/team/invites", json={"role": "employee", "email": "only@alpha.com"}, headers=a.owner).json()
    info = c.get(f"/api/auth/invite/{inv['token']}").json()
    assert info["company_name"] == "Alpha Corp" and info["role"] == "employee"
    wrong = c.post("/api/auth/join", json={"token": inv["token"], "name": "X", "email": "other@x.com", "password": PASSWORD})
    assert wrong.status_code == 403
    ok = c.post("/api/auth/join", json={"token": inv["token"], "name": "X", "email": "only@alpha.com", "password": PASSWORD})
    assert ok.status_code == 200 and ok.json()["user"]["role"] == "employee"
    # single-use (email-locked) invite cannot be reused
    again = c.post("/api/auth/join", json={"token": inv["token"], "name": "Y", "email": "only2@alpha.com", "password": PASSWORD})
    assert again.status_code == 404
    # revoked invite
    inv2 = c.post("/api/team/invites", json={"role": "employee"}, headers=a.owner).json()
    c.delete(f"/api/team/invites/{inv2['id']}", headers=a.owner)
    assert c.get(f"/api/auth/invite/{inv2['token']}").status_code == 404
    assert c.get("/api/auth/invite/made-up-token").status_code == 404


def test_deactivated_user_loses_access(make_company):
    a = make_company("Alpha Corp")
    c = a.client
    emp_id = next(m for m in c.get("/api/team/members", headers=a.owner).json() if m["role"] == "employee")["id"]
    assert c.get("/api/documents", headers=a.emp).status_code == 200
    c.delete(f"/api/team/members/{emp_id}", headers=a.owner)
    assert c.get("/api/documents", headers=a.emp).status_code == 401
