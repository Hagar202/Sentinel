"""The daily brief only knows what really happened, and the Incident guardrail never lets the LLM lower the severity."""
import hashlib
import importlib.util
import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api import main
from sentinel import config, memory
from sentinel.incident_agent import LEVEL, analyze_incident
from sentinel.orchestrator import handle_event
from sentinel.reporter import daily_brief
from tests.fake_llm import ScriptedLLM

TOKEN = "test-token-that-is-long-enough"
LOGIN = {"Authorization": f"Bearer {TOKEN}"}
EMAIL = "From: Microsoft <a@micros0ft-support.xyz>\nSubject: Attack\n\nurgent: confirm your password"


@pytest.fixture(autouse=True)
def offline(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "offline")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "OUTBOX_DIR", tmp_path / "outbox")
    monkeypatch.setattr(config, "DRY_RUN", True)
    monkeypatch.setattr(config, "ADMIN_TOKEN", TOKEN)
    main.BRIEF_CACHE.clear()


# ---------- Daily brief ----------
def test_the_brief_gets_the_real_action_labels(monkeypatch):
    llm = ScriptedLLM(text="Brief.")
    monkeypatch.setattr("sentinel.reporter.get_llm", lambda: llm)
    handle_event("email", {"raw_email": EMAIL})
    html = daily_brief()[1]
    prompt = llm.prompts[-1]
    assert "Alert the security team: Email saved in the outbox (dry run: not sent)" in prompt
    assert "Delete this email from all mailboxes: Waiting for approval" in prompt
    assert "what was already done" not in prompt           # the old, open question that invited invention
    # The counts are written by code, so they are right whatever the LLM says
    assert "1 email saved in the outbox (not sent)" in html and "2 actions waiting for approval" in html


def test_the_brief_is_written_again_after_a_decision(monkeypatch):
    monkeypatch.setattr(main, "daily_brief", lambda use_llm=True: ("s", str(len(memory.pending_actions()))))
    handle_event("email", {"raw_email": EMAIL})
    client = TestClient(main.app, headers=LOGIN)
    assert client.get("/api/reports/brief").json()["html"] == "2"
    client.post("/api/approvals", json={"id": memory.pending_actions()[0]["id"], "decision": "rejected"})
    assert client.get("/api/reports/brief").json()["html"] == "1"


# ---------- Incident guardrail ----------
def logs(failures=0, inside=False, errors=0):
    ssh = [{"time": "Dec 10 06:55:46", "event": "failed login", "user": "root", "ip": "6.6.6.6"}] * failures
    ssh += [{"time": "Dec 10 07:00:00", "event": "successful login", "user": "root", "ip": "6.6.6.6" if inside else "10.0.0.1"}]
    web = [{"time": "Sun Dec 04 04:47:44", "level": "error", "message": "x", "minute": "Sun Dec 04 04:47"}] * errors
    web += [{"time": "Sun Dec 04 04:48:44", "level": "notice", "message": "ok", "minute": "Sun Dec 04 04:48"}] * 10
    ssh = pd.DataFrame(ssh)
    return {"ssh": ssh.assign(minute=ssh["time"].str[:12]), "web": pd.DataFrame(web)}


SCENARIOS = {"ok": logs(), "warning": logs(failures=25), "critical": logs(failures=25, errors=10),
             "attacker inside": logs(failures=25, inside=True)}


@pytest.mark.parametrize("name", SCENARIOS)
@pytest.mark.parametrize("llm_severity", ["ok", "warning", "critical"])
def test_the_llm_cannot_lower_the_severity(name, llm_severity):
    rules = analyze_incident(**SCENARIOS[name], use_llm=False, remember=False)["verdict"]
    assert rules == ("critical" if name == "attacker inside" else name)
    llm = ScriptedLLM(answer=dict(severity=llm_severity, summary="Calm.", status_update="All fine.", actions=[]))
    result = analyze_incident(**SCENARIOS[name], llm=llm, remember=False)
    assert LEVEL[result["verdict"]] == max(LEVEL[rules], LEVEL[llm_severity])
    if LEVEL[llm_severity] < LEVEL[rules]:
        assert result["decided_by"] == "LLM agent + guardrail" and result["extra"]["llm_verdict"] == llm_severity
        assert "All fine" not in result["extra"]["status_update"]                    # the team must not read a calm update
        assert any(a["action"] == "Page the on-call engineer" for a in result["actions"])


# ---------- Datasets that are not in the repo ----------
def test_the_app_explains_missing_arabic_data(tmp_path, monkeypatch):
    monkeypatch.setattr("sentinel.voc_agent.REVIEWS", tmp_path / "arabic_product_reviews.csv")
    main.reviews.cache_clear()
    client = TestClient(main.app, headers=LOGIN)
    for response in [client.get("/api/voc/stats"), client.post("/api/voc/run")]:
        assert response.status_code == 503 and "scripts/get_data.py" in response.json()["detail"]


def test_run_all_still_runs_the_other_agents(tmp_path, monkeypatch):
    ran = []

    def fake(event, data=None):
        if event == "feedback":
            raise main.MissingData("no reviews")
        ran.append(event)

    monkeypatch.setattr(main, "handle_event", fake)
    assert TestClient(main.app, headers=LOGIN).post("/api/run-all").status_code == 200
    assert {"email", "incident", "cost"} <= set(ran)


def test_get_data_only_keeps_the_expected_file(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("get_data", config.ROOT / "scripts" / "get_data.py")
    get_data = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(get_data)
    monkeypatch.setattr(get_data, "DATASETS", tmp_path)
    monkeypatch.setattr(get_data, "FILES", {"a.csv": ("a.csv", hashlib.sha256(b"good").hexdigest())})
    monkeypatch.setattr(get_data, "urlopen", lambda url, timeout: io.BytesIO(b"changed"))
    with pytest.raises(ValueError, match="checksum"):
        get_data.download("a.csv")
    assert not (tmp_path / "a.csv").exists()
    monkeypatch.setattr(get_data, "urlopen", lambda url, timeout: io.BytesIO(b"good"))
    get_data.download("a.csv")
    assert (tmp_path / "a.csv").read_bytes() == b"good"
