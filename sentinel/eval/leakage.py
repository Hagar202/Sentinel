"""Did the ML model already see a test email during training?

The training text is stored without digits and punctuation, so both sides are reduced to plain words first. Then:
- exact: the whole email is in the training data, word for word
- overlap: the largest share of the email's 8-word sequences found in ONE training email (catches small edits)
An email counts as seen if it is an exact copy or the overlap is 50% or more.

The training file (630 MB) is not in this repo, so the answer is saved in sentinel/eval/saved/leakage.csv. To check it:
    set TRAINING_DATA to the path of Emails.csv, then  python -m sentinel.eval.leakage
"""
import os
import re
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from ..email_reader import read_email

SAVED = Path(__file__).parent / "saved" / "leakage.csv"
WORDS = 8
SEEN_FROM = 0.5


def plain_words(text):
    """The training text wrote numbers as "escapenumber": remove that word, and everything that is not a letter."""
    return re.findall(r"[a-z]+", re.sub(r"escapenumber|escapelong", " ", text.lower()))


def sequences(words):
    return {hash(tuple(words[i:i + WORDS])) for i in range(len(words) - WORDS + 1)}


def find_overlap(test_texts, training_rows):
    """test_texts = [text], training_rows = [(label, text)]. One dict per test text."""
    tests = [plain_words(text) for text in test_texts]
    parts = [sequences(words) for words in tests]
    result = [{"words": len(words), "exact": False, "overlap": 0.0, "label": None} for words in tests]
    where, copies = {}, {}
    for i, words in enumerate(tests):
        for part in parts[i]:
            where.setdefault(part, []).append(i)
        if len(words) >= 5:                                  # "ok thanks" is in every mailbox: that is not leakage
            copies.setdefault(tuple(words), []).append(i)

    for label, text in training_rows:
        words = plain_words(text)
        for i in copies.get(tuple(words), []):
            result[i]["exact"], result[i]["label"] = True, label
        hits = Counter(i for part in sequences(words) & where.keys() for i in where[part])
        for i, count in hits.items():
            if (share := count / len(parts[i])) > result[i]["overlap"]:
                result[i]["overlap"] = round(share, 3)
                result[i]["label"] = label if share >= SEEN_FROM or result[i]["label"] is None else result[i]["label"]
    for row in result:
        row["seen"] = bool(row["exact"] or row["overlap"] >= SEEN_FROM)
    return result


def body_of(raw):
    try:
        return read_email(raw)["body"]
    except Exception:                                        # the reader can't open it: the raw text is better than nothing
        return (raw if isinstance(raw, bytes) else raw.encode()).decode("latin-1").partition("\n\n")[2]


def training_rows(path):
    """The same 80% as the training project: dropna, then train_test_split(test_size=0.2, random_state=42, stratify)."""
    from sklearn.model_selection import train_test_split
    data = pd.read_csv(path).dropna().reset_index(drop=True)
    rows, _ = train_test_split(np.arange(len(data)), test_size=0.2, random_state=42, stratify=data["label"])
    data = data.iloc[rows]
    return zip(data["label"], data["text"])


def repeats_of_dev(emails):
    """{email name: True/False}: is a "fresh" phishing email only a copy of one the rules were written with?
    This needs no training data, so it always runs."""
    new = [e for e in emails if e["set"] == "phishing pot (new)"]
    dev = [(1, body_of(e["raw"])) for e in emails if e["set"] == "phishing pot (old)"]
    return {e["name"]: found["seen"] for e, found in zip(new, find_overlap([body_of(e["raw"]) for e in new], dev))}


def main():
    from .emails import all_emails
    emails = all_emails()
    found = find_overlap([body_of(e["raw"]) for e in emails], training_rows(os.environ["TRAINING_DATA"]))
    rows = [{"set": e["set"], "email": e["name"], **f} for e, f in zip(emails, found)]
    SAVED.parent.mkdir(exist_ok=True)
    pd.DataFrame(rows).to_csv(SAVED, index=False, lineterminator="\n")
    print(f"{len(rows):,} emails checked, saved in {SAVED}")


if __name__ == "__main__":
    main()
