import csv
import glob
from datetime import date, timedelta

import pytest

from backend.app import create_app
from backend.cache import cache
from backend.config import Config
from backend.models import db
from backend.models.professional import Professional
from backend.models.service import Service
from backend.models.user import User

ADMIN = "test-admin-password"
PASSWORD = "customer-pass-1"
TOMORROW = (date.today() + timedelta(days=2)).isoformat()


@pytest.fixture
def app(tmp_path, monkeypatch):
    class TestConfig(Config):
        TESTING = True
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{tmp_path / 't.db'}"
        CACHE_TYPE = "SimpleCache"  # same keying rules as Redis, no server needed
        ADMIN_PASSWORD = ADMIN
        MAIL_SERVER = ""

    application = create_app(TestConfig)
    with application.app_context():
        cache.clear()
    monkeypatch.setattr("backend.tasks._make_flask_app", lambda: application)
    monkeypatch.setattr("backend.tasks.EXPORT_FOLDER", str(tmp_path / "exports"))
    return application


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, email, password=PASSWORD):
    res = client.post("/auth/login", json={"email": email, "password": password})
    return res, {"Authorization": f"Bearer {(res.get_json() or {}).get('access_token')}"}


@pytest.fixture
def admin(client):
    return login(client, "admin@hsa.com", ADMIN)[1]


def customer(client, name="alice"):
    client.post("/auth/register/customer", json={"email": f"{name}@x.test", "password": PASSWORD,
                                                 "full_name": name})
    return login(client, f"{name}@x.test")[1]


def professional(app, client, admin, name, category):
    client.post("/auth/register/professional", json={
        "email": f"{name}@x.test", "password": PASSWORD, "full_name": name,
        "service_type": category})
    with app.app_context():
        pid = Professional.query.filter_by(full_name=name).one().id
    client.post(f"/admin/professionals/{pid}/action", json={"action": "approve"}, headers=admin)
    return pid, login(client, f"{name}@x.test")[1]


def service_id(app, category="Cleaning"):
    with app.app_context():
        return Service.query.filter_by(category=category).first().id


def book(client, headers, svc, pid, day=TOMORROW):
    return client.post("/customer/requests", headers=headers, json={
        "service_id": svc, "professional_id": pid, "date_of_request": day})


# ---- secrets and accounts ----------------------------------------------------
def test_no_default_admin_password_and_no_public_signing_key(app, client):
    assert login(client, "admin@hsa.com", "admin123")[0].status_code == 401
    assert "change_this" not in app.config["JWT_SECRET_KEY"]


def test_restart_keeps_a_changed_admin_password(app, client, admin):
    client.post("/auth/change-password", headers=admin,
                json={"old_password": ADMIN, "new_password": "a-new-password"})
    create_app(type("Again", (Config,), {
        "SQLALCHEMY_DATABASE_URI": app.config["SQLALCHEMY_DATABASE_URI"],
        "CACHE_TYPE": "SimpleCache", "ADMIN_PASSWORD": ADMIN}))
    assert login(client, "admin@hsa.com", "a-new-password")[0].status_code == 200
    with app.app_context():
        assert User.query.filter_by(role="admin").count() == 1


def test_short_passwords_rejected_and_logins_do_not_reveal_accounts(client):
    short = {"email": "s@x.test", "password": "short", "full_name": "s"}
    assert client.post("/auth/register/customer", json=short).status_code == 400
    customer(client)
    unknown, _ = login(client, "nobody@x.test", "whatever-1")
    wrong, _ = login(client, "alice@x.test", "whatever-1")
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.get_json() == wrong.get_json()


def test_roles_are_enforced(client):
    assert client.get("/admin/dashboard", headers=customer(client)).status_code == 403
    assert client.get("/admin/dashboard").status_code == 401


# ---- caching ----------------------------------------------------------------
def test_each_professional_sees_only_their_own_summary(app, client, admin):
    _, priya = professional(app, client, admin, "priya", "Cleaning")
    _, rahul = professional(app, client, admin, "rahul", "Plumbing")
    assert client.get("/professional/summary", headers=priya).get_json()["profile"]["full_name"] == "priya"
    assert client.get("/professional/summary", headers=rahul).get_json()["profile"]["full_name"] == "rahul"


def test_category_pages_have_their_own_cache_entries(app, client, admin):
    professional(app, client, admin, "priya", "Cleaning")
    professional(app, client, admin, "rahul", "Plumbing")
    alice = customer(client)
    names = lambda cat: [p["full_name"] for p in
                         client.get(f"/customer/professionals/{cat}", headers=alice).get_json()]
    assert names("Cleaning") == ["priya"] and names("Plumbing") == ["rahul"]
    only = client.get("/customer/services?category=Salon", headers=alice).get_json()["services"]
    everything = client.get("/customer/services", headers=alice).get_json()["services"]
    assert len(only) < len(everything)


def test_admin_changes_show_up_immediately(app, client, admin):
    pid, _ = professional(app, client, admin, "priya", "Cleaning")
    alice = customer(client)
    assert len(client.get("/customer/professionals/Cleaning", headers=alice).get_json()) == 1
    client.post(f"/admin/professionals/{pid}/action", json={"action": "block"}, headers=admin)
    assert client.get("/customer/professionals/Cleaning", headers=alice).get_json() == []


# ---- booking life cycle -------------------------------------------------------
def test_past_dates_and_duplicates_are_rejected(app, client, admin):
    pid, _ = professional(app, client, admin, "priya", "Cleaning")
    alice, svc = customer(client), service_id(app)
    assert book(client, alice, svc, pid, "2001-01-01").status_code == 400
    assert book(client, alice, svc, pid).status_code == 201
    assert book(client, alice, svc, pid).status_code == 409


def test_close_needs_completion_and_rating_is_final(app, client, admin):
    pid, pro = professional(app, client, admin, "priya", "Cleaning")
    alice = customer(client)
    rid = book(client, alice, service_id(app), pid).get_json()["request"]["id"]
    client.post(f"/professional/requests/{rid}/accept", headers=pro)
    assert client.post(f"/customer/requests/{rid}/close", headers=alice).status_code == 400
    client.post(f"/professional/requests/{rid}/complete", headers=pro)
    assert client.post(f"/customer/requests/{rid}/close", headers=alice).status_code == 200
    rate = lambda n: client.post(f"/customer/requests/{rid}/rate", headers=alice, json={"rating": n})
    assert rate(5).status_code == 200 and rate(1).status_code == 409


def test_only_owners_can_act_on_a_request(app, client, admin):
    pid, _ = professional(app, client, admin, "priya", "Cleaning")
    _, other = professional(app, client, admin, "omar", "Cleaning")
    rid = book(client, customer(client), service_id(app), pid).get_json()["request"]["id"]
    assert client.delete(f"/customer/requests/{rid}", headers=customer(client, "mallory")).status_code == 403
    assert client.post(f"/professional/requests/{rid}/accept", headers=other).status_code == 403


def test_professional_with_requests_cannot_be_deleted(app, client, admin):
    pid, _ = professional(app, client, admin, "priya", "Cleaning")
    book(client, customer(client), service_id(app), pid)
    assert client.delete(f"/admin/professionals/{pid}", headers=admin).status_code == 409


# ---- background jobs -----------------------------------------------------------
def test_reports_escape_input_and_send_email_when_configured(app, client, admin, tmp_path, monkeypatch):
    from backend import tasks

    pid, _ = professional(app, client, admin, "priya", "Cleaning")
    evil = "<img src=x onerror=alert(1)>"
    client.post("/auth/register/customer", json={"email": "e@x.test", "password": PASSWORD,
                                                 "full_name": evil})
    book(client, login(client, "e@x.test")[1], service_id(app), pid)
    sent = []
    monkeypatch.setattr("backend.notify.send_html", lambda to, *a: sent.append(to) or True)

    day = date.fromisoformat(TOMORROW)
    assert tasks.monthly_report.apply(args=(day.year, day.month)).get()["emailed"] == 1
    html = "".join(open(f, encoding="utf-8").read()
                   for f in glob.glob(str(tmp_path / "exports/reports/*/*.html")))
    assert "<img src=x" not in html and "&lt;img" in html
    assert tasks.daily_reminder.apply().get()["emailed"] == 1
    assert sent == ["e@x.test", "priya@x.test"]


def test_csv_cells_cannot_become_formulas(app, client, admin):
    from backend import tasks

    pid, pro = professional(app, client, admin, "priya", "Cleaning")
    client.post("/auth/register/customer", json={"email": "f@x.test", "password": PASSWORD,
                                                 "full_name": "=HYPERLINK(1)"})
    user = login(client, "f@x.test")[1]
    rid = book(client, user, service_id(app), pid).get_json()["request"]["id"]
    client.post(f"/professional/requests/{rid}/accept", headers=pro)
    client.post(f"/professional/requests/{rid}/complete", headers=pro)
    result = tasks.export_csv.apply().get()
    with open(result["file"], newline="", encoding="utf-8") as handle:
        assert list(csv.reader(handle))[1][5] == "'=HYPERLINK(1)"


def test_email_is_off_without_a_server(app):
    from backend.notify import send_html

    with app.app_context():
        assert send_html("a@x.test", "s", "<p>b</p>") is False


def test_health(client):
    assert client.get("/health").get_json() == {"status": "ok"}


def test_december_report_covers_december_only(app, client, admin, tmp_path, monkeypatch):
    # December is the month whose end falls in the next year.
    from backend import tasks

    pid, _ = professional(app, client, admin, "priya", "Cleaning")
    client.post("/auth/register/customer", json={"email": "d@x.test", "password": PASSWORD, "full_name": "Dee"})
    headers = login(client, "d@x.test")[1]
    year = date.today().year + 1
    for day in (f"{year}-12-31", f"{year + 1}-01-01"):
        assert book(client, headers, service_id(app), pid, day=day).status_code == 201
    monkeypatch.setattr("backend.notify.send_html", lambda to, *a: True)

    result = tasks.monthly_report.apply(args=(year, 12)).get()
    assert result.get("emailed") == 1, result
    html = "".join(open(f, encoding="utf-8").read()
                   for f in glob.glob(str(tmp_path / f"exports/reports/{year}-12/*.html")))
    assert f"{year}-12-31" in html and f"{year + 1}-01-01" not in html
