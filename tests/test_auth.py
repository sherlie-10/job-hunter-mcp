from demo.app import create_app
from demo.evaluation import evaluate

KEY = "test-session-key-" * 4
PASSWORD = "test-only-access-password-123456"

def test_owner_access_code_and_logout():
    app = create_app(auth_settings={"WORKSPACE_SESSION_KEY":KEY,"WORKSPACE_ACCESS_PASSWORD":PASSWORD})
    client = app.test_client()
    assert client.get("/workspace").status_code == 302
    assert client.get("/?mode=sample").status_code == 200
    assert client.get("/engineering").status_code == 200
    assert client.get("/api/status").status_code == 200
    assert client.post("/login",data={"password":PASSWORD}).status_code == 403
    client.get("/login")
    with client.session_transaction() as s: csrf=s["login_csrf"]
    assert client.post("/login",data={"csrf":csrf,"password":"wrong"}).status_code == 403
    with client.session_transaction() as s: csrf=s["login_csrf"]
    result=client.post("/login",data={"csrf":csrf,"password":PASSWORD})
    assert result.status_code==302
    assert "Secure" in result.headers["Set-Cookie"] and "HttpOnly" in result.headers["Set-Cookie"]
    assert client.get("/workspace?mode=sample").status_code==200
    assert client.post("/logout").status_code==403
    with client.session_transaction() as s: csrf=s["logout_csrf"]
    assert client.post("/logout",data={"csrf":csrf}).status_code==302
    assert client.get("/workspace").status_code==302

def test_partial_configuration_locks_workspace():
    client=create_app(auth_settings={"WORKSPACE_SESSION_KEY":KEY}).test_client()
    assert client.get("/workspace").status_code==302
    assert b"temporarily disabled" in client.get("/login").data
    assert client.get("/?mode=sample").status_code==200

def test_google_owner_allowlist():
    settings={"WORKSPACE_SESSION_KEY":KEY,"GOOGLE_CLIENT_ID":"fake-id","GOOGLE_CLIENT_SECRET":"fake-secret","WORKSPACE_OWNER_EMAIL":"owner@example.com"}
    class FakeOAuth:
        def authorize_access_token(self): return {"userinfo":self.info,"access_token":"not-stored"}
        def authorize_redirect(self,uri): return "redirect "+uri
    fake=FakeOAuth()
    client=create_app(auth_settings=settings,oauth_client=fake).test_client()
    assert client.get("/workspace").status_code==302
    fake.info={"email":"other@example.com","email_verified":True,"sub":"other"}
    assert client.get("/auth/callback").status_code==403
    fake.info={"email":"owner@example.com","email_verified":False,"sub":"owner"}
    assert client.get("/auth/callback").status_code==403
    fake.info={"email":"owner@example.com","email_verified":True,"sub":"owner"}
    assert client.get("/auth/callback").status_code==302
    assert client.get("/workspace?mode=sample").status_code==200
    with client.session_transaction() as s: assert "access_token" not in s

def test_engineering_synthetic_regression():
    results=evaluate()
    assert len(results)==10 and all(r["passed"] for r in results)
    client=create_app(auth_settings={}).test_client()
    r=client.get("/engineering")
    assert r.status_code==200 and b"10/10" in r.data
    assert b"measured production accuracy" in r.data
