"""
test_app.py
Automated functional / integration tests for KenyaBudget Tracker.
Run from the project root with:  python -m pytest -v
"""
from datetime import date

import app as app_module
from app import db, User, Expense, Budget, kes_filter, generate_reset_token, verify_reset_token, send_reset_email
from conftest import register, login

TODAY = date.today().isoformat()


def add_expense(client, amount, category="Food", description="test"):
    return client.post("/expenses/add", data={
        "date": TODAY, "amount": str(amount),
        "category": category, "description": description,
    }, follow_redirects=True)


def set_budget(client, category, amount):
    return client.post("/budgets", data={"category": category, "amount": str(amount)},
                       follow_redirects=True)


# ---------------------------------------------------------------- authentication
def test_register_creates_user_with_hashed_password(client):
    r = register(client)
    assert b"Account created" in r.data
    user = User.query.filter_by(username="noel").first()
    assert user is not None
    assert user.password_hash != "secret123"
    assert user.check_password("secret123")


def test_register_rejects_duplicate_username(client):
    register(client)
    r = register(client, email="other@example.com")
    assert b"already exists" in r.data
    assert User.query.count() == 1


def test_register_rejects_mismatched_passwords(client):
    r = client.post("/register", data={
        "username": "noel", "email": "n@e.com",
        "password": "secret123", "confirm_password": "different"})
    assert b"Passwords must match" in r.data
    assert User.query.count() == 0


def test_login_success_and_failure(client):
    register(client)
    assert b"Welcome back" in login(client).data
    client.get("/logout")
    assert b"Invalid username or password" in login(client, password="wrong").data


def test_protected_routes_redirect_when_logged_out(client):
    for path in ["/dashboard", "/expenses", "/budgets", "/reports", "/expenses/add"]:
        r = client.get(path)
        assert r.status_code == 302 and "/login" in r.headers["Location"]


# ---------------------------------------------------------------- expenses CRUD
def test_add_expense(auth_client):
    r = add_expense(auth_client, 500, "Food", "Lunch")
    assert b"added successfully" in r.data
    e = Expense.query.one()
    assert float(e.amount) == 500.0 and e.category == "Food"


def test_add_expense_validation_rejects_zero_and_negative(auth_client):
    for bad in ["0", "-50"]:
        add_expense(auth_client, bad)
    assert Expense.query.count() == 0


def test_edit_expense(auth_client):
    add_expense(auth_client, 500)
    eid = Expense.query.one().id
    auth_client.post(f"/expenses/edit/{eid}", data={
        "date": TODAY, "amount": "750", "category": "Rent", "description": "changed"},
        follow_redirects=True)
    e = db.session.get(Expense, eid)
    assert float(e.amount) == 750.0 and e.category == "Rent"


def test_delete_expense(auth_client):
    add_expense(auth_client, 500)
    eid = Expense.query.one().id
    auth_client.post(f"/expenses/delete/{eid}", follow_redirects=True)
    assert Expense.query.count() == 0


def test_expense_filter_by_category(auth_client):
    add_expense(auth_client, 100, "Food")
    add_expense(auth_client, 200, "Rent")
    r = auth_client.get("/expenses?category=Rent")
    assert b"200.00" in r.data and b"100.00" not in r.data


# ---------------------------------------------------------------- budgets & alerts
def test_budget_warning_at_80_percent(auth_client):
    set_budget(auth_client, "Food", 1000)
    r = add_expense(auth_client, 850, "Food")
    assert b"nearing your Food budget" in r.data


def test_budget_exceeded_alert(auth_client):
    set_budget(auth_client, "Food", 1000)
    r = add_expense(auth_client, 1200, "Food")
    assert b"EXCEEDED" in r.data


def test_no_alert_when_well_under_budget(auth_client):
    set_budget(auth_client, "Food", 1000)
    r = add_expense(auth_client, 100, "Food")
    assert b"EXCEEDED" not in r.data and b"nearing" not in r.data


def test_budget_update_does_not_duplicate(auth_client):
    set_budget(auth_client, "Food", 1000)
    set_budget(auth_client, "Food", 2000)
    assert Budget.query.count() == 1
    assert float(Budget.query.one().amount) == 2000.0


# ---------------------------------------------------------------- data isolation
def test_user_cannot_edit_or_delete_another_users_expense(client):
    register(client, "alice", "a@e.com")
    login(client, "alice")
    add_expense(client, 500)
    eid = Expense.query.one().id
    client.get("/logout")

    register(client, "bob", "b@e.com")
    login(client, "bob")
    client.post(f"/expenses/delete/{eid}", follow_redirects=True)
    assert Expense.query.count() == 1          # still there
    r = client.get(f"/expenses/edit/{eid}", follow_redirects=True)
    assert b"Expense not found" in r.data


# ---------------------------------------------------------------- reports & helpers
def test_dashboard_totals(auth_client):
    set_budget(auth_client, "Food", 1000)
    add_expense(auth_client, 300, "Food")
    r = auth_client.get("/dashboard")
    assert b"300.00" in r.data and b"1,000.00" in r.data and b"700.00" in r.data


def test_csv_export(auth_client):
    add_expense(auth_client, 500, "Food", "Lunch")
    r = auth_client.get("/reports/export_csv")
    assert r.status_code == 200 and r.mimetype == "text/csv"
    assert b"Date,Category,Amount (KES),Description" in r.data
    assert b"500.00" in r.data


def test_reports_page_renders(auth_client):
    add_expense(auth_client, 500, "Food")
    assert auth_client.get("/reports").status_code == 200


def test_kes_filter_formatting():
    assert kes_filter(2450) == "KES 2,450.00"
    assert kes_filter(0) == "KES 0.00"
    assert kes_filter(None) == "KES 0.00"


def test_pwa_assets_served(client):
    for path in ["/static/manifest.json", "/static/service-worker.js",
                 "/static/icons/icon-192.png", "/static/icons/icon-512.png"]:
        assert client.get(path).status_code == 200


def test_unknown_route_returns_404_page(client):
    r = client.get("/no-such-page")
    assert r.status_code == 404 and b"Page not found" in r.data


# ---------------------------------------------------------------- password recovery
def _capture_reset_emails(monkeypatch):
    sent = []
    monkeypatch.setattr(app_module, "send_reset_email", lambda user, link: sent.append((user.email, link)))
    return sent


def _token_for(username="noel"):
    return generate_reset_token(User.query.filter_by(username=username).first())


def test_login_page_links_to_forgot_password(client):
    r = client.get("/login")
    assert b"Forgot password?" in r.data and b"/forgot-password" in r.data


def test_forgot_password_page_renders(client):
    r = client.get("/forgot-password")
    assert r.status_code == 200 and b"Send Reset Link" in r.data


def test_forgot_password_sends_link_for_known_email(client, monkeypatch):
    sent = _capture_reset_emails(monkeypatch)
    register(client)
    r = client.post("/forgot-password", data={"email": "NOEL@example.com"}, follow_redirects=True)
    assert b"reset link has been sent" in r.data
    assert len(sent) == 1 and sent[0][0] == "noel@example.com"
    assert "/reset-password/" in sent[0][1]


def test_forgot_password_gives_same_message_for_unknown_email(client, monkeypatch):
    sent = _capture_reset_emails(monkeypatch)
    r = client.post("/forgot-password", data={"email": "nobody@example.com"}, follow_redirects=True)
    assert b"reset link has been sent" in r.data   # no hint that the email is unknown
    assert sent == []


def test_reset_password_changes_password(client):
    register(client)
    token = _token_for()
    r = client.post(f"/reset-password/{token}", data={
        "password": "brandnew456", "confirm_password": "brandnew456"}, follow_redirects=True)
    assert b"password has been reset" in r.data
    assert b"Invalid username or password" in login(client, password="secret123").data
    assert b"Welcome back" in login(client, password="brandnew456").data


def test_reset_link_can_only_be_used_once(client):
    register(client)
    token = _token_for()
    client.post(f"/reset-password/{token}", data={
        "password": "brandnew456", "confirm_password": "brandnew456"})
    r = client.get(f"/reset-password/{token}", follow_redirects=True)
    assert b"invalid or has expired" in r.data


def test_expired_token_is_rejected(client, monkeypatch):
    register(client)
    token = _token_for()
    monkeypatch.setitem(app_module.app.config, "PASSWORD_RESET_MAX_AGE", -1)
    assert verify_reset_token(token) is None


def test_tampered_token_is_rejected(client):
    register(client)
    token = _token_for()
    assert verify_reset_token(token + "x") is None
    r = client.get(f"/reset-password/{token}x", follow_redirects=True)
    assert b"invalid or has expired" in r.data


def test_reset_rejects_mismatched_passwords(client):
    register(client)
    token = _token_for()
    r = client.post(f"/reset-password/{token}", data={
        "password": "brandnew456", "confirm_password": "different789"})
    assert b"Passwords must match" in r.data
    assert User.query.filter_by(username="noel").first().check_password("secret123")


def test_reset_link_is_printed_when_no_mail_server(client, capsys):
    register(client)
    user = User.query.filter_by(username="noel").first()
    send_reset_email(user, "http://example.test/reset-password/abc")
    assert "http://example.test/reset-password/abc" in capsys.readouterr().out


def test_reset_email_is_sent_through_smtp_when_configured(client, monkeypatch):
    register(client)
    user = User.query.filter_by(username="noel").first()
    log = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout=None): log["host"], log["port"] = host, port
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self): log["tls"] = True
        def login(self, u, p): log["login"] = (u, p)
        def send_message(self, msg): log["msg"] = msg

    monkeypatch.setattr(app_module.smtplib, "SMTP", FakeSMTP)
    for key, val in {"MAIL_SERVER": "smtp.test", "MAIL_USERNAME": "me@test", "MAIL_PASSWORD": "pw",
                     "MAIL_SENDER": "me@test", "MAIL_USE_TLS": True}.items():
        monkeypatch.setitem(app_module.app.config, key, val)

    send_reset_email(user, "http://example.test/reset-password/abc")
    assert log["host"] == "smtp.test" and log["tls"] and log["login"] == ("me@test", "pw")
    assert log["msg"]["To"] == "noel@example.com"
    assert "http://example.test/reset-password/abc" in log["msg"].get_content()


def test_mail_failure_does_not_crash_or_leak(client, monkeypatch):
    register(client)

    class BrokenSMTP:
        def __init__(self, *a, **k): raise OSError("network down")

    monkeypatch.setattr(app_module.smtplib, "SMTP", BrokenSMTP)
    monkeypatch.setitem(app_module.app.config, "MAIL_SERVER", "smtp.test")
    r = client.post("/forgot-password", data={"email": "noel@example.com"}, follow_redirects=True)
    assert r.status_code == 200 and b"reset link has been sent" in r.data


# ---------------------------------------------------------------- privacy, account and production settings
def test_privacy_notice_is_public_and_linked_in_footer(client):
    r = client.get("/privacy")
    assert r.status_code == 200 and b"Privacy Notice" in r.data
    assert b"Data Protection Act, 2019" in r.data
    assert b"/privacy" in client.get("/login").data      # footer link on every page


def test_registration_requires_consent(client):
    r = client.post("/register", data={
        "username": "noel", "email": "n@e.com",
        "password": "secret123", "confirm_password": "secret123"})
    assert b"must agree to the Privacy Notice" in r.data
    assert User.query.count() == 0


def test_account_page_requires_login_and_shows_details(client):
    assert client.get("/account").status_code == 302
    register(client); login(client)
    r = client.get("/account")
    assert r.status_code == 200 and b"noel@example.com" in r.data and b"Delete my account" in r.data


def test_export_my_data_contains_expenses_and_budgets(auth_client):
    set_budget(auth_client, "Food", 1000)
    add_expense(auth_client, 250, "Food", "Lunch")
    r = auth_client.get("/account/export")
    assert r.status_code == 200 and r.mimetype == "text/csv"
    assert b"EXPENSES" in r.data and b"250.00" in r.data and b"BUDGETS" in r.data and b"1000.00" in r.data


def test_delete_account_removes_user_and_all_data(auth_client):
    set_budget(auth_client, "Food", 1000)
    add_expense(auth_client, 250, "Food")
    r = auth_client.post("/account/delete", data={"password": "secret123", "confirm": "DELETE"},
                         follow_redirects=True)
    assert b"permanently deleted" in r.data
    assert User.query.count() == 0 and Expense.query.count() == 0 and Budget.query.count() == 0
    assert auth_client.get("/dashboard").status_code == 302      # logged out


def test_delete_account_needs_correct_password_and_confirmation(auth_client):
    add_expense(auth_client, 250)
    r = auth_client.post("/account/delete", data={"password": "wrong", "confirm": "DELETE"}, follow_redirects=True)
    assert b"not correct" in r.data and User.query.count() == 1
    r = auth_client.post("/account/delete", data={"password": "secret123", "confirm": "delete"}, follow_redirects=True)
    assert b"capital letters" in r.data and User.query.count() == 1 and Expense.query.count() == 1


def test_delete_only_removes_own_data(client):
    register(client, "alice", "a@e.com"); login(client, "alice"); add_expense(client, 100)
    client.get("/logout")
    register(client, "bob", "b@e.com"); login(client, "bob"); add_expense(client, 200)
    client.post("/account/delete", data={"password": "secret123", "confirm": "DELETE"})
    assert User.query.count() == 1 and User.query.first().username == "alice"
    assert Expense.query.count() == 1 and float(Expense.query.first().amount) == 100.0


def test_security_headers_present(client):
    r = client.get("/login")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "Referrer-Policy" in r.headers


def _run_in_production_mode(script, extra_env=None):
    """Run a snippet in a fresh Python process that believes it is on the live server."""
    import os, subprocess, sys, tempfile
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    db_path = tempfile.mkstemp(suffix=".db")[1]
    env = {**os.environ, "RENDER": "true", "DATABASE_URL": f"sqlite:///{db_path}"}
    env.pop("SECRET_KEY", None)
    env.update(extra_env or {})
    return subprocess.run([sys.executable, "-c", script], cwd=root, env=env, capture_output=True, text=True)


def test_production_refuses_to_start_with_default_secret_key():
    result = _run_in_production_mode("import app")
    assert result.returncode != 0 and "SECRET_KEY" in result.stderr


def test_production_uses_secure_cookies_and_https_reset_links():
    script = '''
import app as m
m.app.config["WTF_CSRF_ENABLED"] = False
sent = []
m.send_reset_email = lambda user, link: sent.append(link)
c = m.app.test_client()
H = {"X-Forwarded-Proto": "https", "X-Forwarded-Host": "kenya.onrender.com"}
c.post("/register", data={"username": "noel", "email": "n@e.com", "password": "secret123",
       "confirm_password": "secret123", "agree": "y"}, headers=H)
r = c.post("/login", data={"username": "noel", "password": "secret123"}, headers=H)
cookie = r.headers.get("Set-Cookie", "")
c.get("/logout", headers=H)
c.post("/forgot-password", data={"email": "n@e.com"}, headers=H)
print("COOKIE", cookie)
print("LINK", sent[0])
print("HSTS", r.headers.get("Strict-Transport-Security"))
'''
    result = _run_in_production_mode(script, {"SECRET_KEY": "a-long-random-test-secret"})
    out = result.stdout
    assert result.returncode == 0, result.stderr
    assert "Secure" in out and "HttpOnly" in out and "SameSite=Lax" in out
    assert "LINK https://kenya.onrender.com/reset-password/" in out
    assert "HSTS max-age=31536000" in out
