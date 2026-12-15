"""Download the datasets that are not in this repo.

    python scripts/get_data.py          the Arabic files (the web app needs them)
    python scripts/get_data.py --eval   also the test emails of `python -m sentinel.eval` (about 150 MB)

The Arabic reviews and word list were published for research without a license, so we may use them but not share them
again. This script takes them from the authors' own repository: always the same version, and the checksum is checked.
The test emails are real mail (some of it attacks): they stay inside archives in datasets/fresh, never as single files.
"""
import csv
import hashlib
import sys
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

import requests

DATASETS = Path(__file__).resolve().parent.parent / "datasets"
SOURCE = ("https://raw.githubusercontent.com/hadyelsahar/large-arabic-sentiment-analysis-resouces/"
          "2a99dc508c0203eb8ef733fa29228fba2aa61682/")
FILES = {   # file here: (file there, sha256)
    "arabic_product_reviews.csv": ("datasets/PROD.csv", "b2b1c98b7fc180f2ad447c948efdc38bb96b53ee6966bf677f7485d089a6d298"),
    "arabic_sentiment_lexicon.csv": ("lexicons/PROD_lex.csv", "f99c66f175a14dc60c2d61956293e1c662f424823a6e0b49ca6dae0a8d37f478"),
}

FRESH = DATASETS / "fresh"
SPAMASSASSIN = "https://spamassassin.apache.org/old/publiccorpus/"
NORMAL_EMAILS = {
    "20030228_easy_ham.tar.bz2": "2b7b65904bcfcc31d2b5f51946f2d261370b257402cbbd62930b46ab83367438",
    "20030228_easy_ham_2.tar.bz2": "b4bd3dc5ae5b40f38e99a0e41ad7d16b428b56e818e3a6ffa07330d62004dd38",
    "20030228_hard_ham.tar.bz2": "ce2ce67880643dbde65ea7f85bffbfe4417349c4bd80b6b0de56262ae6b0a9c9",
}
PHISHING_POT = "https://raw.githubusercontent.com/rf-peixoto/phishing_pot/9bd4695f987b79e67d72c3b274aa91458b041b52/email/"
PHISHING_LIST = DATASETS.parent / "sentinel" / "eval" / "phishing_test.csv"      # 1,000 names picked at random, seed 42


def download(name):
    source, checksum = FILES[name]
    save(DATASETS / name, SOURCE + source, checksum)


def save(path, url, checksum):
    name = path.name
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == checksum:
        return print(f"{name}: already here")
    with urlopen(url, timeout=60) as answer:
        data = answer.read()
    if hashlib.sha256(data).hexdigest() != checksum:
        raise ValueError(f"{name}: the downloaded file is not the expected one (wrong checksum), nothing was saved")
    path.write_bytes(data)
    print(f"{name}: downloaded ({len(data):,} bytes)")


THREAD = threading.local()                       # each thread keeps one connection open: 1,000 new ones get blocked


def get_phishing_email(row):
    """One email, checked with the checksum git gave it in the source repository. Four tries: long downloads can hiccup."""
    for wait in (2, 10, 30, None):
        try:
            if not hasattr(THREAD, "session"):
                THREAD.session = requests.Session()
            answer = THREAD.session.get(PHISHING_POT + row["name"], timeout=20)
            answer.raise_for_status()
            data = answer.content
            break
        except requests.RequestException:        # (a kind of OSError)
            if wait is None:
                raise
            time.sleep(wait)
    if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != row["git_sha"]:
        raise ValueError(f"{row['name']}: wrong checksum")
    return row["name"], data


def download_test_emails():
    FRESH.mkdir(exist_ok=True)
    for name, checksum in NORMAL_EMAILS.items():
        save(FRESH / name, SPAMASSASSIN + name, checksum)
    path = FRESH / "phishing_pot_test.zip"
    if path.exists():
        return print(f"{path.name}: already here")
    with open(PHISHING_LIST, encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    unfinished = path.with_suffix(".part")       # saved every 50 emails: stopped in the middle? run it again, it continues
    done = set()
    if unfinished.exists() and zipfile.is_zipfile(unfinished):
        with zipfile.ZipFile(unfinished) as archive:
            done = set(archive.namelist())
    todo = [row for row in rows if row["name"] not in done]
    with ThreadPoolExecutor(4) as pool:
        for start in range(0, len(todo), 50):
            emails = list(pool.map(get_phishing_email, todo[start:start + 50]))
            with zipfile.ZipFile(unfinished, "a" if done or start else "w", zipfile.ZIP_DEFLATED) as archive:
                for name, data in emails:
                    archive.writestr(name, data)
            print(f"{path.name}: {len(done) + start + len(emails):,} of {len(rows):,} emails", flush=True)
    unfinished.replace(path)                     # the .zip name appears only when every email is inside


if __name__ == "__main__":
    try:
        for file in FILES:
            download(file)
        if "--eval" in sys.argv:
            download_test_emails()
    except (OSError, ValueError) as error:
        sys.exit(f"Download failed: {error}")
