"""Actions: every pending action is listed and decided by its own id, labels say what really happened,
the guardrail never lets the LLM soften the rules, and no outbox email is lost."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from api.main import app
from sentinel import config, memory, reporter
from sentinel.incident_agent import analyze_incident
from sentinel.orchestrator import handle_event
from sentinel.phishing_agent import LEVEL, analyze_email
from tests.fake_llm import ScriptedLLM
from tests.needs import needs

TOKEN = "test-token-that-is-long-enough"
client = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
DELETE = "Delete this email from all mailboxes"


@pytest.fixture(autouse=True)
def offline(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "offline")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "OUTBOX_DIR", tmp_path / "outbox")
    monkeypatch.setattr(config, "DRY_RUN", True)
    monkeypatch.setattr(config, "ADMIN_TOKEN", TOKEN)
    monkeypatch.setattr(config, "LLM_RATE_LIMIT", 1000)
    monkeypatch.setattr(config, "LLM_RETRY_WAIT", 0)


def phishing_email(n):
    return f"From: Microsoft <a@micros0ft-support{n}.xyz>\nSubject: Attack {n}\n\nurgent: confirm your password"


def safe_email():
    return "From: Sara <sara@sentinel-demo.com>\nSubject: Lunch\n\nLunch is at one. See you there."


# ---------- 1. Approvals ----------
def test_a_new_email_does_not_hide_older_pending_actions():
    for raw in [phishing_email(1), phishing_email(2), safe_email()]:
        analyze_email(raw)
    waiting = client.get("/api/approvals").json()
    assert sorted((w["title"], w["action"]) for w in waiting) == [
        ("Attack 1", "Block the domain micros0ft-support1.xyz"), ("Attack 1", DELETE),
        ("Attack 2", "Block the domain micros0ft-support2.xyz"), ("Attack 2", DELETE)]
    assert len({w["id"] for w in waiting}) == 4 and len({w["result_id"] for w in waiting}) == 2
    assert client.get("/api/overview").json()["waiting"] == 4


def test_a_decision_is_only_about_one_email():
    analyze_email(phishing_email(1))
    first = next(w for w in client.get("/api/approvals").json() if w["action"] == DELETE)
    assert client.post("/api/approvals", json={"id": first["id"], "decision": "approved"}).status_code == 200
    analyze_email(phishing_email(2))
    deletes = [w for w in client.get("/api/approvals").json() if w["action"] == DELETE]
    assert [d["title"] for d in deletes] == ["Attack 2"]
    log = client.get("/api/decisions").json()
    assert [(d["action_id"], d["title"], d["decision"]) for d in log] == [(first["id"], "Attack 1", "approved")]


def test_wrong_decisions_are_refused():
    result = analyze_email(phishing_email(1))
    actions = {a["action"]: a["id"] for a in result["actions"]}

    def decide(action_id, decision="approved"):
        return client.post("/api/approvals", json={"id": action_id, "decision": decision}).status_code

    assert decide(999) == 404
    assert decide(actions["Alert the security team"]) == 409          # it never needed an approval
    assert decide(actions[DELETE], "maybe") == 400
    assert decide(actions[DELETE]) == 200
    assert decide(actions[DELETE], "rejected") == 409                 # already decided
    assert len(memory.decisions()) == 1


def test_an_old_database_keeps_its_results_and_decisions():
    """A database from before this change: no action ids, decisions saved by text."""
    def old_result(time, title):
        return {"time": time, "agent": "Phishing Triage", "title": title, "verdict": "phishing", "score": 9, "findings": [],
                "summary": "s", "steps": [], "decided_by": "rules (offline)", "extra": {},
                "actions": [{"action": "Alert the security team", "needs_approval": False}, {"action": DELETE, "needs_approval": True}]}

    with closing(sqlite3.connect(config.DB_PATH)) as conn:
        conn.execute("CREATE TABLE results (time TEXT, agent TEXT, verdict TEXT, sender TEXT, data TEXT)")
        conn.execute("CREATE TABLE decisions (time TEXT, agent TEXT, action TEXT, decision TEXT)")
        for time, title in [("2026-11-04 10:00:00", "One"), ("2026-11-04 11:00:00", "Two"), ("2026-11-04 12:00:00", "Three")]:
            conn.execute("INSERT INTO results VALUES (?, 'Phishing Triage', 'phishing', 'bad@x.com', ?)",
                         (time, json.dumps(old_result(time, title))))
        conn.execute("INSERT INTO decisions VALUES ('2026-11-04 11:30:00', 'Phishing Triage', ?, 'approved')", (DELETE,))
        conn.commit()

    for _ in range(2):              # the second time, nothing is converted again
        assert [r["title"] for r in memory.all_results()] == ["Three", "Two", "One"]
        assert memory.times_seen("bad@x.com") == 3
        assert [w["title"] for w in client.get("/api/approvals").json()] == ["Three", "One"]     # "Two" was on screen then
        assert [(d["title"], d["decision"]) for d in memory.decisions()] == [("Two", "approved")]


# ---------- 2. Honest labels ----------
def labels(result):
    return {a["action"]: a["label"] for a in result["actions"]}


def test_labels_say_what_really_happened():
    result = handle_event("email", {"raw_email": phishing_email(1), "reported_by": "a@b.com"})["result"]
    assert labels(result)["Reply to the employee who reported it"] == "Email saved in the outbox (dry run: not sent)"
    assert labels(result)["Alert the security team"] == "Email saved in the outbox (dry run: not sent)"
    assert labels(result)[DELETE] == "Waiting for approval"
    assert labels(memory.all_results()[0]) == labels(result)                  # the saved result says the same

    action_id = next(a["id"] for a in result["actions"] if a["action"] == DELETE)
    answer = client.post("/api/approvals", json={"id": action_id, "decision": "approved"}).json()
    assert answer["label"] == "Approved (not executed: dry run)"
    assert labels(memory.all_results()[0])[DELETE] == "Approved (not executed: dry run)"


@needs("logs")
def test_nothing_is_called_done_when_nothing_ran():
    result = handle_event("email", {"raw_email": phishing_email(1)})["result"]       # nobody to reply to
    assert labels(result)["Reply to the employee who reported it"] == "Suggested"
    llm = ScriptedLLM(answer=dict(severity="warning", summary="s", status_update="u",
                                  actions=[{"action": "Watch the logs for one hour", "risky": False}]))
    assert labels(analyze_incident(llm=llm))["Watch the logs for one hour"] == "Suggested"


def test_labels_with_real_email(monkeypatch):
    monkeypatch.setattr(config, "DRY_RUN", False)
    monkeypatch.setattr("sentinel.orchestrator.send_email", lambda to, subject, html: f"sent to {to}")
    result = handle_event("email", {"raw_email": phishing_email(1), "reported_by": "a@b.com"})["result"]
    assert labels(result)["Alert the security team"] == "Email sent"
    action_id = next(a["id"] for a in result["actions"] if a["action"] == DELETE)
    answer = client.post("/api/approvals", json={"id": action_id, "decision": "approved"}).json()
    assert answer["label"] == "Approved (not executed: do it by hand)"


# ---------- 3. The guardrail: the LLM can be stricter than the rules, never weaker ----------
SUSPICIOUS = "From: Ali <ali@partner-company.com>\nReply-To: ali@other-company.com\nSubject: Invoice\n\nPlease see the invoice for October."


def llm_says(verdict):
    return ScriptedLLM(answer=dict(verdict=verdict, confidence="high", summary="Looks fine.", reply_to_employee="It is safe, go ahead."))


def test_the_llm_cannot_turn_suspicious_into_safe():
    rules = analyze_email(SUSPICIOUS, use_llm=False, remember=False)
    assert rules["verdict"] == "suspicious" and 3 <= rules["score"] <= 5
    result = analyze_email(SUSPICIOUS, llm=llm_says("safe"))
    assert result["verdict"] == "suspicious" and result["decided_by"] == "LLM agent + guardrail"
    assert result["extra"]["llm_verdict"] == "safe"
    assert "safe" not in result["extra"]["reply_to_employee"].lower()          # the employee must not read "it is safe"


@pytest.mark.parametrize("raw", [safe_email(), SUSPICIOUS, phishing_email(1)])
@pytest.mark.parametrize("verdict", ["safe", "suspicious", "phishing"])
def test_the_final_verdict_is_the_stricter_one(raw, verdict):
    rules = analyze_email(raw, use_llm=False, remember=False)["verdict"]
    final = analyze_email(raw, llm=llm_says(verdict), remember=False)["verdict"]
    assert LEVEL[final] == max(LEVEL[rules], LEVEL[verdict])


# ---------- 4. Outbox ----------
def test_emails_saved_at_the_same_instant_are_all_kept(monkeypatch):
    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 15, 10, 0, 0)

    monkeypatch.setattr(reporter, "datetime", Frozen)
    names = {reporter.send_email("a@b.com", f"Email {n}", "<p>x</p>") for n in range(5)}
    files = [f.read_text(encoding="utf-8") for f in config.OUTBOX_DIR.glob("*.html")]
    assert len(names) == len(files) == 5
    assert all(any(f"Email {n}" in text for text in files) for n in range(5))
