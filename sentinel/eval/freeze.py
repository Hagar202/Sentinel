"""The freeze: proof that the rules were NOT changed after we looked at the test emails.

`python -m sentinel.eval.freeze` saves a fingerprint of everything that decides a rule verdict (the checks, the email
reader, the ML model, the thresholds, the company settings). It was committed BEFORE the first run on the test emails.
Every evaluation compares the rules with that fingerprint and says so in EVALUATION.md if something changed.
"""
import hashlib
import json
from pathlib import Path

from .. import config, phishing_agent

FROZEN = Path(__file__).parent / "frozen_rules.json"
FILES = ["sentinel/checks.py", "sentinel/email_reader.py", "models/model.pkl", "models/vectorizer.pkl"]


def fingerprint_of(path):
    data = path.read_bytes()
    if path.suffix == ".py":                         # Windows and Linux end lines differently: same code, same fingerprint
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def current_rules():
    rules = {name: fingerprint_of(config.ROOT / name) for name in FILES}
    rules["phishing_score"] = phishing_agent.PHISHING_SCORE
    rules["suspicious_score"] = phishing_agent.SUSPICIOUS_SCORE
    rules["company"] = [config.COMPANY_DOMAIN, *config.EXEC_NAMES]
    return rules


def changed_since_freeze():
    """The names of the frozen parts that are different now ([] = the rules are still frozen)."""
    frozen, now = json.loads(FROZEN.read_text(encoding="utf-8")), current_rules()
    return [name for name in now if now[name] != frozen.get(name)]


if __name__ == "__main__":
    FROZEN.write_text(json.dumps(current_rules(), indent=2) + "\n", encoding="utf-8")
    print(f"Rules frozen in {FROZEN}")
