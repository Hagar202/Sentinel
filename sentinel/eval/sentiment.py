"""Arabic sentiment: the word list against "always the most common answer" and a pretrained Arabic model.

The pretrained model needs torch (pip install -r requirements-eval.txt), so its answers are saved in saved/camelbert.csv
(row number + answer, never the review text: the reviews have no license). To make them again:
    python -m sentinel.eval.sentiment
"""
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

from ..voc_agent import guess_sentiment, load_lexicon, load_reviews
from .report import section, table
from .stats import SEED, mcnemar, multiclass, with_interval

LABELS = ["positive", "neutral", "negative"]
MODEL = "CAMeL-Lab/bert-base-arabic-camelbert-da-sentiment"
REVISION = "b0df630d23e5aa5f8a326017605337f6d0863ecd"       # always the same version of the model
# The same weights (checked: all 202 tensors are identical, byte for byte) as safetensors, a format that can't run code when it is
# loaded. The original file is an old pickle, and PyTorch rightly refuses to open it.
SAFE_WEIGHTS = "53c6f0f9f64dc756eb7fbc7aeb6cc2078edf7775"
SAVED = Path(__file__).parent / "saved" / "camelbert.csv"


def split():
    """80% dev / 20% test, the same share of each label, fixed seed. The index = the row in the reviews file."""
    reviews = load_reviews()
    return train_test_split(reviews, test_size=0.2, random_state=SEED, stratify=reviews["sentiment"])


def ask_camelbert(texts, batch=16):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(MODEL, revision=REVISION)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL, revision=SAFE_WEIGHTS, use_safetensors=True).eval()
    answers = []
    for start in range(0, len(texts), batch):
        tokens = tokenizer(texts[start:start + batch], truncation=True, max_length=512, padding=True, return_tensors="pt")
        with torch.no_grad():
            best = model(**tokens).logits.argmax(dim=1).tolist()
        answers += [model.config.id2label[i] for i in best]
    return answers


def run():
    dev, test = split()
    saved = pd.read_csv(SAVED, index_col="row")["camelbert"]
    if set(saved.index) != set(test.index):
        raise ValueError("saved/camelbert.csv is for another split: run python -m sentinel.eval.sentiment")
    lexicon = load_lexicon()
    majority = dev["sentiment"].mode()[0]
    guesses = {f"Always \"{majority}\"": [majority] * len(test),
               "Word list (what Sentinel uses)": [guess_sentiment(text, lexicon) for text in test["text"]],
               "CAMeLBERT-DA sentiment": saved[test.index].tolist()}
    results = {name: multiclass(test["sentiment"], guess, LABELS) for name, guess in guesses.items()}
    columns = [("accuracy", "Accuracy"), ("macro_f1", "Macro-F1"), *((f"f1_{label}", f"F1 {label}") for label in LABELS)]
    main = table(f"{len(test):,} held-out reviews: value (95% confidence interval)", ["Method", *(c for _, c in columns)],
                 [[name, *(with_interval(r[key]) for key, _ in columns)] for name, r in results.items()])
    truth = test["sentiment"].tolist()
    right = {name: [t == g for t, g in zip(truth, guess)] for name, guess in guesses.items()}
    names = list(guesses)
    test_result = mcnemar(right[names[1]], right[names[2]])
    confusion = [table(f"Confusion matrix: {name}", ["Truth", *LABELS],
                       [[t, *(sum(a == t and b == g for a, b in zip(truth, guesses[name])) for g in LABELS)] for t in LABELS])
                 for name in names[1:]]
    p = test_result["p_value"]
    text = [f"Labels come from the star rating. Split: {len(dev):,} dev / {len(test):,} test reviews, stratified, seed {SEED}. "
            + "Test labels: " + ", ".join(f"{int(n)} {label}" for label, n in test["sentiment"].value_counts().items()) + ".",
            f"McNemar test, word list vs CAMeLBERT: only the word list is right on {test_result['only_first']} reviews, only CAMeLBERT on "
            f"{test_result['only_second']}; p {'< 0.001' if p < 0.001 else f'= {p:.3f}'}.",
            "The word list has an advantage: its authors built it from this same review collection, so it may have seen the test reviews. "
            "CAMeLBERT was fine-tuned on tweets, never on product reviews.",
            f"Model: {MODEL}, version {REVISION[:8]}, used as published (no training here)."]
    rows = pd.DataFrame({"row": test.index, "truth": truth, "word_list": guesses[names[1]], "camelbert": guesses[names[2]]})
    return section("sentiment", "3. Arabic sentiment", text, [main, *confusion],
                   {"methods": results, "mcnemar": test_result, "test": len(test), "dev": len(dev)}), {"sentiment_reviews": rows}


if __name__ == "__main__":
    _, held_out = split()
    SAVED.parent.mkdir(exist_ok=True)
    pd.DataFrame({"row": held_out.index, "camelbert": ask_camelbert(held_out["text"].tolist())}).to_csv(
        SAVED, index=False, lineterminator="\n")
    print(f"{len(held_out)} reviews read, saved in {SAVED}")
