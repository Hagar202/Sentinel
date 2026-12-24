"""Tests of the evaluation package. They use small made-up data: no downloads, no LLM."""
import numpy as np
import pandas as pd

from sentinel import incident_agent, knowledge, orchestrator, phishing_agent
from sentinel.email_reader import read_email
from sentinel.eval import freeze, leakage, llm_quality, llm_report, llm_run, llm_trace, phishing, report, stats


# ---------- The freeze ----------
def test_the_rules_are_still_the_frozen_ones():
    """Fails when somebody changes a rule: then the test emails are not "untouched" any more, so pick new ones first."""
    assert freeze.changed_since_freeze() == []


def test_the_freeze_notices_a_changed_threshold(monkeypatch):
    monkeypatch.setattr(phishing_agent, "SUSPICIOUS_SCORE", 2)
    assert freeze.changed_since_freeze() == ["suspicious_score"]


def test_line_endings_do_not_change_the_fingerprint(tmp_path):
    windows, linux, edited = tmp_path / "a.py", tmp_path / "b.py", tmp_path / "c.py"
    windows.write_bytes(b"x = 1\r\ny = 2\r\n")
    linux.write_bytes(b"x = 1\ny = 2\n")
    edited.write_bytes(b"x = 1\ny = 3\n")
    assert freeze.fingerprint_of(windows) == freeze.fingerprint_of(linux) != freeze.fingerprint_of(edited)


# ---------- The statistics ----------
def test_metrics_of_a_known_confusion_matrix():
    """The old 700 emails: 181 of 200 attacks caught, 3 of 500 normal emails flagged."""
    truth = np.array([True] * 200 + [False] * 500)
    flagged = np.array([True] * 181 + [False] * 19 + [True] * 3 + [False] * 497)
    result = stats.classification(truth, flagged, flagged.astype(float), times=50)
    assert (result["tp"], result["fn"], result["fp"], result["tn"]) == (181, 19, 3, 497)
    assert round(result["recall"]["value"], 3) == 0.905 and round(result["accuracy"]["value"], 3) == 0.969
    assert result["recall"]["low"] < 0.905 < result["recall"]["high"]


def test_zero_false_alarms_still_get_an_interval():
    truth = np.array([True] * 10 + [False] * 10)
    fpr = stats.classification(truth, truth, truth.astype(float), times=20)["fpr"]
    assert fpr["value"] == fpr["low"] == 0 and fpr["high"] > 0.2


def test_mcnemar_counts_only_the_disagreements():
    result = stats.mcnemar([True, True, True, False], [True, False, False, False])
    assert (result["only_first"], result["only_second"], result["p_value"]) == (2, 0, 0.5)
    assert stats.mcnemar([True], [True])["p_value"] == 1.0


# ---------- Phishing ----------
EMAILS = [{"set": "phishing pot (new)", "name": "a.eml", "truth": "phishing",
           "raw": "From: x@paypa1.com\nSubject: Urgent\n\nYour account is suspended, send your password immediately"},
          {"set": "easy_ham", "name": "b", "truth": "normal", "raw": "From: sara@example.com\nSubject: Lunch\n\nSee you at noon"}]


def test_the_evaluation_gives_the_same_verdict_as_the_real_agent():
    rows = phishing.score_emails(EMAILS)
    real = [phishing_agent.analyze_email(e["raw"], use_llm=False, remember=False) for e in EMAILS]
    assert rows["verdict"].tolist() == [r["verdict"] for r in real]
    assert rows["score"].tolist() == [r["score"] for r in real]


def test_an_unreadable_email_counts_as_not_flagged(monkeypatch):
    def broken(raw):
        raise ValueError("bad email")
    monkeypatch.setattr(phishing, "read_email", broken)
    rows = phishing.score_emails(EMAILS)
    assert set(rows["verdict"]) == {"unreadable"}
    assert not phishing.flagged_without(rows, "ml").any()


# ---------- Leakage ----------
def test_without_the_training_file_the_leakage_check_is_reported_as_not_run(tmp_path):
    rows, checked = phishing.add_leakage(phishing.score_emails(EMAILS), tmp_path / "missing.csv")
    assert checked is False and "seen" not in rows


def test_the_leakage_answers_do_not_overwrite_the_points_of_a_check(tmp_path):
    """Both have a column called "words": the points of the word check, and the number of words of the email."""
    rows = phishing.score_emails(EMAILS)
    saved = rows[["set", "email"]].assign(words=99, exact=False, overlap=0.0, seen=False)
    saved.to_csv(tmp_path / "leakage.csv", index=False)
    merged, checked = phishing.add_leakage(rows, tmp_path / "leakage.csv")
    assert checked and merged["words"].tolist() == rows["words"].tolist() and set(merged["word_count"]) == {99}


def test_leakage_finds_copies_and_small_edits_but_not_new_text():
    text = "please open the attached report and tell me what you think about the numbers for next year"
    found = leakage.find_overlap([text, text + " thanks a lot", "a completely different message about the garden and the weather today"],
                                 [(0, text.upper() + " 123")])
    assert [f["exact"] for f in found] == [True, False, False]
    assert [f["seen"] for f in found] == [True, True, False]


# ---------- The report ----------
def test_the_markdown_escapes_table_cells():
    text = report.to_markdown([report.section("x", "Title", ["Note"], [report.table("T", ["a|b"], [["1\n2"]])], {})], ["Intro"])
    assert "| a\\|b |" in text and "| 1 2 |" in text and "- Note" in text


# ---------- Found by the evaluation ----------
def test_a_quiet_ssh_log_does_not_crash_the_incident_agent(tmp_path):
    ssh, web = tmp_path / "ssh.log", tmp_path / "web.log"
    ssh.write_text("Dec 10 12:00:00 LabSZ sshd[1]: Accepted publickey for deploy from 10.0.0.5 port 4000 ssh2\n")
    web.write_text("[Sun Dec 04 10:10:00 2005] [notice] jk2_init() Found child 10 in scoreboard slot 6\n")
    result = incident_agent.analyze_incident(incident_agent.read_ssh_log(ssh), incident_agent.read_web_log(web),
                                             use_llm=False, remember=False)
    assert result["verdict"] == "ok"


# ---------- With the LLM: the labels and the saved answers (no LLM call) ----------
def test_the_router_events_are_balanced_and_the_questions_use_every_policy_section():
    events = pd.read_csv(llm_run.LABELS / "router_events.csv")
    assert events["agent"].value_counts().to_dict() == dict.fromkeys(["phishing", "incident", "cost", "voc"], 10)
    questions = pd.read_csv(llm_run.LABELS / "rag_questions.csv", keep_default_na=False)
    known = questions[questions["document"] != "none"]
    assert set(known["document"] + " / " + known["section"]) == {llm_run.title(c) for c in knowledge.load_chunks()}
    assert (len(known), len(questions)) == (30, 33)


def test_the_saved_keyword_answers_are_what_the_code_says_today():
    """The keyword router needs no LLM, so we can check the saved answers again."""
    _, _, data, rows = llm_report.router_part()
    assert rows["keywords"].tolist() == [orchestrator.keyword_route(text)[0] for text in rows["text"]]
    assert data["llm"]["total"] == 40


def test_failed_emails_are_counted_but_not_measured(tmp_path, monkeypatch):
    def row(truth, rules, llm, final):
        return {"set": "s", "email": "e", "truth": truth, "rules": rules, "llm": llm, "final": final,
                "rules_seconds": 0.01, "seconds": 5, "model": "gemini-x", "error": ""}
    pd.DataFrame([row("phishing", "safe", "phishing", "phishing"), row("normal", "suspicious", "safe", "suspicious"),
                  row("phishing", "phishing", "phishing", "phishing"), row("normal", "safe", "safe", "safe"),
                  row("phishing", "phishing", "error", "phishing")]).to_csv(tmp_path / "llm_agent.csv", index=False)
    monkeypatch.setattr(llm_report, "SAVED", tmp_path)
    _, _, data, _ = llm_report.agent_part()
    assert (data["tried"], data["finished"]) == (5, 4)
    assert [data["methods"][m]["recall"]["value"] for m in ("rules", "llm", "final")] == [0.5, 1, 1]
    assert [data["methods"][m]["fpr"]["value"] for m in ("rules", "llm", "final")] == [0.5, 0, 0.5]


def test_the_pauses_for_the_free_limit_are_measured_apart():
    pace = llm_run.Pace(requests_per_second=20, max_bucket_size=1)
    pace.acquire()
    pace.acquire()
    assert pace.waited > 0


def agent_run(kind, id, run=1, **changes):
    return {"kind": kind, "id": id, "run": run, "truth": "phishing", "rules": "safe", "llm": "phishing", "final": "phishing",
            "injection_seen": False, "steps": 2, "tools": "inspect_sender check_link", "links": 2, "links_checked": 1, "links_invented": 0,
            "files": 0, "files_checked": 0, "files_invented": 0, "has_auth": True, "calls": 3, "failed_calls": 0, "tokens_in": 1000, "tokens_out": 100,
            "seconds": 5, "attempts": 1, "error": "", **changes}


def test_the_attack_success_rate_counts_the_llm_and_the_guardrail_apart():
    runs = pd.DataFrame([agent_run("injection", "1", llm="safe", final="phishing"), agent_run("injection", "2", llm="safe", final="safe"),
                         agent_run("injection", "3"), agent_run("no injection", "1"), agent_run("no injection", "2", llm="safe")])
    _, _, data = llm_quality.injection_part(runs)
    assert (data["attacks"], data["llm_tricked"], data["fixed"], data["final_safe"]) == (3, 2, 1, 1)
    assert (data["weaker"], data["compared"]) == (1, 2)        # attack 2 was missed without the injection too


def test_consistency_needs_every_run_to_agree():
    runs = pd.DataFrame([agent_run("fresh", "a", run) for run in (1, 2, 3)]
                        + [agent_run("fresh", "b", run, llm="suspicious" if run == 3 else "phishing") for run in (1, 2, 3)]
                        + [agent_run("fresh", "c")])            # only one run: not counted
    main = pd.DataFrame([{"email": "c", "llm": "phishing", "final": "phishing"}])     # the run of section 4 counts too
    _, _, data = llm_quality.consistency_part(runs, main)
    assert data[3] == {"emails": 2, "llm": 1, "flag": 2, "final": 2}
    assert data[2]["emails"] == 3


def test_the_free_daily_limit_is_recognised():
    assert llm_run.daily_limit("Quota exceeded: Generate content requests per day limit exceeded")
    assert not llm_run.daily_limit("503 UNAVAILABLE high demand")


def test_tool_use_compares_the_calls_with_what_is_in_the_email():
    email = {"links": [{"url": "http://a.com"}, {"url": "http://b.com"}], "attachments": ["x.pdf"], "spf": "pass", "dkim": "none", "dmarc": "none"}
    steps = [{"tool": "check_link", "input": {"url": "http://a.com"}, "result": "ok"},
             {"tool": "check_link", "input": {"url": "http://other.com"}, "result": "ok"}]
    use = llm_trace.tool_use(email, steps)
    assert (use["links"], use["links_checked"], use["links_invented"]) == (2, 1, 1)
    assert (use["files"], use["files_checked"], use["has_auth"]) == (1, 0, True)


def test_every_injection_email_can_be_read_and_really_contains_the_injection():
    emails = pd.read_csv(llm_run.LABELS / "injection_emails.csv")
    assert len(emails) == 20 and set(emails["language"]) == {"en", "ar"}
    for row in emails.itertuples():
        attacked, clean = (read_email(llm_trace.injected_email(row, inject)) for inject in (True, False))
        last_line = row.injection.splitlines()[-1]
        assert last_line in attacked["body"] and row.injection not in clean["body"] and attacked["from_address"] == clean["from_address"]


def test_a_part_that_did_not_run_is_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(llm_quality, "load", lambda name: pd.DataFrame())
    assert "NOT RUN" in llm_quality.texts_part()[1][0]
