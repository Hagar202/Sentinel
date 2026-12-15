"""Security tests: path traversal, HTML injection (stored XSS), login and rate limit."""
import asyncio
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient

from api import main
from sentinel import config, memory
from sentinel.orchestrator import alert_node
from sentinel.reporter import alert_email, daily_brief, send_email
from sentinel.results import make_result
from tests.needs import needs

TOKEN = "test-token-that-is-long-enough"
LOGIN = {"Authorization": f"Bearer {TOKEN}"}
INDEX = (config.ROOT / "frontend" / "dist" / "index.html").read_bytes()
client = TestClient(main.app)


@pytest.fixture(autouse=True)
def offline(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "offline")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "OUTBOX_DIR", tmp_path / "outbox")
    monkeypatch.setattr(config, "DRY_RUN", True)
    monkeypatch.setattr(config, "ADMIN_TOKEN", TOKEN, raising=False)
    monkeypatch.setattr(config, "LLM_RATE_LIMIT", 1000, raising=False)
    monkeypatch.setattr("sentinel.cost_agent.PRICES_URL", "http://localhost:1/none")
    main.BRIEF_CACHE.clear()


# ---------- 1. Path traversal ----------
def raw_get(raw_path):
    """GET without an HTTP client: clients clean up '../' before sending, attackers don't."""
    sent, asked = [], []

    async def receive():
        if asked:
            await asyncio.Event().wait()       # the client stays connected and sends nothing more
        asked.append(1)
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
             "path": unquote(raw_path), "raw_path": raw_path.encode(), "query_string": b"", "root_path": "",
             "headers": [(b"host", b"testserver")], "client": ("test", 1), "server": ("testserver", 80)}
    asyncio.run(main.app(scope, receive, send))
    return sent[0]["status"], b"".join(m.get("body", b"") for m in sent[1:])


ROOT = config.ROOT.as_posix()
ESCAPES = [
    "/../../pytest.ini", "/..%2f..%2fpytest.ini", "/%2e%2e%2f%2e%2e%2fpytest.ini", "/%2e%2e/%2e%2e/pytest.ini",
    "/..\\..\\pytest.ini", "/..%5c..%5cpytest.ini", "/%2e%2e%5c%2e%2e%5cpytest.ini", "/assets/../../../pytest.ini",
    "/assets%2f..%2f..%2f..%2fpytest.ini", "/x/..%2f..%2f..%2fpytest.ini",
    f"/{ROOT}/pytest.ini", f"//{ROOT}/pytest.ini", f"/%2f{ROOT.lstrip('/')}/pytest.ini",
    "/" + ROOT.replace("/", "%5c") + "%5cpytest.ini",
]


@pytest.mark.parametrize("path", ESCAPES)
def test_files_outside_the_web_app_are_never_served(path):
    status, body = raw_get(path.replace(" ", "%20"))
    assert b"[pytest]" not in body
    assert status == 404 or body == INDEX


@pytest.mark.parametrize("path", ["/%00", "/logo.svg%00", "/logo.svg:stream", "/%5c%5cserver%5cshare%5cfile", "/C:", "/."])
def test_strange_paths_do_not_crash(path):
    status, body = raw_get(path)
    assert status == 404 or body == INDEX


def test_the_web_app_itself_still_works():
    assert raw_get("/")[1] == INDEX and raw_get("/approvals")[1] == INDEX       # React routes -> index.html
    assert raw_get("/logo.svg")[1] == (config.ROOT / "frontend" / "dist" / "logo.svg").read_bytes()


# ---------- 2. Stored XSS ----------
ATTACKS = ["<img src=x onerror=alert(1)>", "<script>alert(1)</script>"]


def assert_harmless(html):
    assert "<img" not in html and "<script" not in html
    assert "&lt;img" in html or "&lt;script" in html      # still visible, as text


def attack_result(attack):
    return make_result("Phishing Triage", attack, "phishing", 9, [{"reason": f"Found {attack}", "points": 3}],
                       f"Summary {attack}", [{"action": f"Block {attack}", "needs_approval": True}],
                       extra={"status_update": attack, "reply_to_employee": attack})


@pytest.mark.parametrize("attack", ATTACKS)
def test_alert_email_escapes_everything(attack):
    html = alert_email(attack_result(attack))[1]
    assert_harmless(html)
    assert html.count(attack.replace("<", "&lt;").replace(">", "&gt;")) == 5      # title, reason, summary, action, status


@pytest.mark.parametrize("attack", ATTACKS)
def test_daily_brief_escapes_titles_and_llm_text(attack, monkeypatch):
    from tests.fake_llm import ScriptedLLM
    memory.save(attack_result(attack))
    assert_harmless(daily_brief(use_llm=False)[1])
    monkeypatch.setattr("sentinel.reporter.get_llm", lambda: ScriptedLLM(text=f"Brief {attack}"))
    assert_harmless(daily_brief()[1])


@pytest.mark.parametrize("attack", ATTACKS)
def test_outbox_escapes_the_subject_and_the_reply(attack, monkeypatch):
    send_email("a@b.com", attack, "<p>hi</p>")
    assert_harmless(next(config.OUTBOX_DIR.glob("*.html")).read_text(encoding="utf-8"))

    sent = []
    monkeypatch.setattr("sentinel.orchestrator.send_email", lambda to, subject, html: sent.append(html))
    alert_node({"result": attack_result(attack), "data": {"reported_by": "a@b.com"}})
    assert len(sent) == 2                       # the reply to the employee + the alert to the security team
    for html in sent:
        assert_harmless(html)


@pytest.mark.parametrize("attack", ATTACKS)
def test_uploaded_email_with_html_subject_is_harmless_everywhere(attack):
    raw = f"From: Microsoft <a@micros0ft-support.xyz>\nSubject: {attack}\n\nurgent: confirm your password".encode()
    result = client.post("/api/phishing/upload", files={"file": ("x.eml", raw)}, headers=LOGIN).json()
    assert result["verdict"] == "phishing"
    assert_harmless(client.get("/api/reports/brief").json()["html"])
    assert "<img" not in str(client.get("/api/outbox").json()) and "<script" not in str(client.get("/api/outbox").json())


# ---------- 3. Login + rate limit ----------
LLM_ENDPOINTS = [("/api/run-all", None), ("/api/ask", {"text": "our AI bill"}),
                 ("/api/phishing/analyze", {"name": "legit_internal.eml"}), ("/api/incident/run", None),
                 ("/api/costs/run", {"budget": 1}), ("/api/voc/run", None), ("/api/evaluation/llm", {"emails_each": 1}),
                 ("/api/reports/send", None)]
PROTECTED = LLM_ENDPOINTS + [("/api/approvals", {"id": 1, "decision": "approved"})]


@pytest.mark.parametrize("path, body", PROTECTED)
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": "Bearer كلمة".encode()},
                                     {"Authorization": f"Basic {TOKEN}"}])
def test_protected_endpoints_need_the_token(path, body, headers):
    budget = config.AI_MONTHLY_BUDGET
    assert client.post(path, json=body, headers=headers).status_code == 401
    assert memory.all_results() == [] and memory.decisions() == [] and config.AI_MONTHLY_BUDGET == budget


def test_upload_needs_the_token():
    assert client.post("/api/phishing/upload", files={"file": ("x.eml", b"Subject: x\n\ny")}).status_code == 401


def test_every_post_endpoint_is_protected():
    """A new POST endpoint without a login fails here."""
    paths = [path for path, methods in main.app.openapi()["paths"].items() if "post" in methods]
    assert len(paths) >= 10
    for path in paths:
        assert client.post(path).status_code == 401, path


def test_the_right_token_works():
    assert client.get("/api/auth/check").status_code == 401
    assert client.get("/api/auth/check", headers=LOGIN).status_code == 200
    memory.save(attack_result("x"))
    body = {"id": client.get("/api/approvals").json()[0]["id"], "decision": "approved"}
    assert client.post("/api/approvals", json=body, headers=LOGIN).status_code == 200
    assert len(memory.decisions()) == 1


@pytest.mark.parametrize("token", ["", "short"])
def test_no_or_weak_admin_token_locks_the_endpoints(token, monkeypatch):
    monkeypatch.setattr(config, "ADMIN_TOKEN", token)
    response = client.post("/api/run-all", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 503 and "ADMIN_TOKEN" in response.json()["detail"]


def test_read_only_pages_stay_public():
    for path in ["/api/health", "/api/overview", "/api/approvals", "/api/decisions", "/api/reports/brief", "/api/outbox"]:
        assert client.get(path).status_code == 200, path


def test_only_a_logged_in_user_makes_the_llm_write_the_brief(monkeypatch):
    used = []
    monkeypatch.setattr(main, "daily_brief", lambda use_llm=True: used.append(use_llm) or ("s", f"llm={use_llm}"))
    assert client.get("/api/reports/brief").json()["html"] == "llm=False"
    assert client.get("/api/reports/brief", headers=LOGIN).json()["html"] == "llm=True"
    assert client.get("/api/reports/brief").json()["html"] == "llm=True"       # the saved brief costs nothing
    assert used == [False, True]


@needs("logs")
def test_llm_endpoints_share_one_rate_limit(monkeypatch):
    from api import security
    monkeypatch.setattr(config, "LLM_RATE_LIMIT", 2)
    security.llm_calls.clear()
    body = {"name": "legit_internal.eml"}
    assert client.post("/api/phishing/analyze", json=body).status_code == 401      # strangers can't use up the limit
    assert client.post("/api/phishing/analyze", json=body, headers=LOGIN).status_code == 200
    assert client.post("/api/incident/run", headers=LOGIN).status_code == 200
    blocked = client.post("/api/phishing/analyze", json=body, headers=LOGIN)
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) >= 1
    assert client.get("/api/auth/check", headers=LOGIN).status_code == 200          # only LLM endpoints are limited
    security.llm_calls[0] -= 61                                                     # one minute later
    assert client.post("/api/phishing/analyze", json=body, headers=LOGIN).status_code == 200
