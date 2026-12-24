"""The evaluation emails: the old 700 (dev set) and the fresh ones (test set, never used to write a rule)."""
import tarfile
import zipfile

from .. import config
from ..evaluation import real_emails

FRESH = config.ROOT / "datasets" / "fresh"
PHISHING_ZIP = FRESH / "phishing_pot_test.zip"
NORMAL = {"20030228_easy_ham.tar.bz2": "easy_ham", "20030228_easy_ham_2.tar.bz2": "easy_ham_2",
          "20030228_hard_ham.tar.bz2": "hard_ham"}


def dev_emails():
    return [{"set": "phishing pot (old)" if truth == "phishing" else "enron", "name": name if truth == "phishing" else f"row {i - 200}",
             "truth": truth, "raw": raw} for i, (name, truth, raw) in enumerate(real_emails())]


def test_emails():
    """Read straight from the archives: no attack is ever written to the disk as a file somebody could open."""
    if not PHISHING_ZIP.exists():
        raise FileNotFoundError("The test emails are missing. Download them with:  python scripts/get_data.py --eval")
    emails = []
    with zipfile.ZipFile(PHISHING_ZIP) as archive:
        for name in archive.namelist():
            emails.append({"set": "phishing pot (new)", "name": name, "truth": "phishing", "raw": archive.read(name)})
    for file, folder in NORMAL.items():
        with tarfile.open(FRESH / file) as archive:
            for member in sorted((m for m in archive if m.isfile() and not m.name.endswith("cmds")), key=lambda m: m.name):
                emails.append({"set": folder, "name": member.name.split("/")[-1], "truth": "normal",
                               "raw": archive.extractfile(member).read()})
    return emails


def all_emails():
    return dev_emails() + test_emails()
