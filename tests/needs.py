"""Skip a test, with a clear message, when the real data it reads is not on this computer."""
import pytest

from sentinel import config

FILES = {
    "logs": ["logs/OpenSSH_2k.log", "logs/Apache_2k.log"],
    "azure": ["azure_llm_trace_conv.csv", "azure_llm_trace_code.csv"],
    "emails": ["phishing_pot", "enron_ham.csv"],
    "arabic": ["arabic_product_reviews.csv", "arabic_sentiment_lexicon.csv"],
}


def needs(*names):
    missing = [file for name in names for file in FILES[name] if not (config.ROOT / "datasets" / file).exists()]
    return pytest.mark.skipif(bool(missing), reason=f"missing datasets/: {', '.join(missing)} "
                                                    "(Arabic files: python scripts/get_data.py, the others: git checkout datasets)")
