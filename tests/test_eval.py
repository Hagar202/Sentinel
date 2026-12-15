"""Tests of the evaluation package. They use small made-up data: no downloads, no LLM."""
from sentinel import phishing_agent
from sentinel.eval import freeze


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
