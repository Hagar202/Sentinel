"""Download the datasets that are not in this repo.   Usage:  python scripts/get_data.py

The Arabic reviews and word list were published for research without a license, so we may use them but not share them
again. This script takes them from the authors' own repository: always the same version, and the checksum is checked.
"""
import hashlib
import sys
from pathlib import Path
from urllib.request import urlopen

DATASETS = Path(__file__).resolve().parent.parent / "datasets"
SOURCE = ("https://raw.githubusercontent.com/hadyelsahar/large-arabic-sentiment-analysis-resouces/"
          "2a99dc508c0203eb8ef733fa29228fba2aa61682/")
FILES = {   # file here: (file there, sha256)
    "arabic_product_reviews.csv": ("datasets/PROD.csv", "b2b1c98b7fc180f2ad447c948efdc38bb96b53ee6966bf677f7485d089a6d298"),
    "arabic_sentiment_lexicon.csv": ("lexicons/PROD_lex.csv", "f99c66f175a14dc60c2d61956293e1c662f424823a6e0b49ca6dae0a8d37f478"),
}


def download(name):
    path, (source, checksum) = DATASETS / name, FILES[name]
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == checksum:
        return print(f"{name}: already here")
    with urlopen(SOURCE + source, timeout=60) as answer:
        data = answer.read()
    if hashlib.sha256(data).hexdigest() != checksum:
        raise ValueError(f"{name}: the downloaded file is not the expected one (wrong checksum), nothing was saved")
    path.write_bytes(data)
    print(f"{name}: downloaded ({len(data):,} bytes)")


if __name__ == "__main__":
    try:
        for file in FILES:
            download(file)
    except (OSError, ValueError) as error:
        sys.exit(f"Download failed: {error}")
