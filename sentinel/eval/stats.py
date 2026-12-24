"""The statistics: metrics with their 95% confidence interval, and the McNemar test."""
import numpy as np
from scipy.stats import binomtest
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score

SEED = 42
RESAMPLES = 2000


def percent(value, digits=1):
    return "n/a" if value is None or np.isnan(value) else f"{value * 100:.{digits}f}%"


def wilson(hits, total):
    """The 95% interval of a proportion, from a formula. It also works for 0 out of n, where the bootstrap can't."""
    low, high = binomtest(int(hits), int(total)).proportion_ci(method="wilson")
    return float(low), float(high)


def rates(truth, flagged):
    """truth, flagged = arrays of True/False (True = phishing / the email was flagged)."""
    tp, fn = int((truth & flagged).sum()), int((truth & ~flagged).sum())
    fp, tn = int((~truth & flagged).sum()), int((~truth & ~flagged).sum())
    recall, fpr = tp / max(tp + fn, 1), fp / max(fp + tn, 1)
    precision = tp / max(tp + fp, 1)
    return {"recall": recall, "fpr": fpr, "precision": precision, "accuracy": (tp + tn) / max(len(truth), 1),
            "f1": 2 * tp / max(2 * tp + fp + fn, 1)}, {"tp": tp, "fn": fn, "fp": fp, "tn": tn}


def resamples(truth, seed=SEED, times=RESAMPLES):
    """Bootstrap: draw phishing from the phishing and normal from the normal emails, with replacement."""
    random = np.random.default_rng(seed)
    phishing, normal = np.flatnonzero(truth), np.flatnonzero(~truth)
    for _ in range(times):
        yield np.concatenate([random.choice(phishing, len(phishing)), random.choice(normal, len(normal))])


def classification(truth, flagged, score, times=RESAMPLES):
    """Every metric as {"value", "low", "high"}, plus the confusion matrix counts."""
    truth, flagged, score = np.asarray(truth, bool), np.asarray(flagged, bool), np.asarray(score, float)

    def all_metrics(rows):
        return {**rates(truth[rows], flagged[rows])[0], "roc_auc": roc_auc_score(truth[rows], score[rows]),
                "pr_auc": average_precision_score(truth[rows], score[rows])}

    values, counts = all_metrics(np.arange(len(truth))), rates(truth, flagged)[1]
    draws = [all_metrics(rows) for rows in resamples(truth, times=times)]
    result = {}
    for name, value in values.items():
        low, high = np.percentile([d[name] for d in draws], [2.5, 97.5])
        result[name] = {"value": float(value), "low": float(low), "high": float(high)}
    for name, hits, total in [("recall", counts["tp"], counts["tp"] + counts["fn"]),
                              ("fpr", counts["fp"], counts["fp"] + counts["tn"])]:
        if hits in (0, total):                       # every resample gives the same number: use the formula instead
            result[name]["low"], result[name]["high"] = wilson(hits, total)
    return {**result, **counts}


def mcnemar(first_right, second_right):
    """Two methods on the SAME items: is the difference real or luck? Exact test on the items where only one is right."""
    first_right, second_right = np.asarray(first_right, bool), np.asarray(second_right, bool)
    only_first, only_second = int((first_right & ~second_right).sum()), int((~first_right & second_right).sum())
    total = only_first + only_second
    return {"only_first": only_first, "only_second": only_second,
            "p_value": float(binomtest(only_first, total, 0.5).pvalue) if total else 1.0}


def multiclass(truth, guess, labels, times=RESAMPLES):
    """Accuracy, macro-F1 and the F1 of each class, for the sentiment models."""
    truth, guess = np.asarray(truth), np.asarray(guess)
    random = np.random.default_rng(SEED)

    def all_metrics(rows):
        f1 = f1_score(truth[rows], guess[rows], labels=labels, average=None, zero_division=0)
        return {"accuracy": (truth[rows] == guess[rows]).mean(), "macro_f1": f1.mean(),
                **{f"f1_{label}": value for label, value in zip(labels, f1)}}

    values = all_metrics(np.arange(len(truth)))
    draws = [all_metrics(random.integers(0, len(truth), len(truth))) for _ in range(times)]
    return {name: {"value": float(value), "low": float(np.percentile([d[name] for d in draws], 2.5)),
                   "high": float(np.percentile([d[name] for d in draws], 97.5))} for name, value in values.items()}


def with_interval(metric, as_percent=True):
    """"90.5% (86.0-94.5)" or "0.981 (0.970-0.990)" """
    if as_percent:
        return f"{percent(metric['value'])} ({metric['low'] * 100:.1f}-{metric['high'] * 100:.1f})"
    return f"{metric['value']:.3f} ({metric['low']:.3f}-{metric['high']:.3f})"
