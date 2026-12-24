"""Phishing: the frozen rules on the old emails (dev) and on fresh ones (test). No LLM."""
import pandas as pd
from joblib import Parallel, delayed

from .. import checks
from ..email_reader import read_email
from ..phishing_agent import decide
from . import leakage
from .emails import all_emails
from .freeze import changed_since_freeze
from .report import section, table
from .stats import classification, percent, rates, resamples, with_interval, wilson

METRICS = [("recall", "Recall (attacks caught)"), ("fpr", "False positive rate"), ("precision", "Precision"),
           ("f1", "F1"), ("accuracy", "Accuracy"), ("roc_auc", "ROC-AUC of the score"), ("pr_auc", "PR-AUC of the score")]
CHECKS = {check.__name__.removeprefix("check_"): check for check in checks.ALL_CHECKS}
NAMES = {"authentication": "SPF / DKIM / DMARC", "sender": "Sender", "links": "Links", "words": "Words",
         "injection": "Prompt injection", "attachments": "Attachments", "ml": "ML model"}


def points_per_check(raw):
    """{"sender": 3, "ml": -1, ...}, or None if the email reader can't open the email."""
    try:
        email = read_email(raw)
    except Exception:
        return None
    return {name: sum(f["points"] for f in check(email)) for name, check in CHECKS.items()}


def score_emails(emails):
    """One row per email: the points of every check, the score and the verdict of the rules."""
    rows = []
    for email in emails:
        points = points_per_check(email["raw"])
        score = sum(points.values()) if points else 0
        rows.append({"set": email["set"], "email": email["name"], "truth": email["truth"], **(points or dict.fromkeys(CHECKS, 0)),
                     "score": score, "verdict": decide(score) if points else "unreadable"})
    return pd.DataFrame(rows)


def flagged_without(rows, check):
    """Which emails are still flagged when one check is switched off?"""
    readable = rows["verdict"] != "unreadable"
    return (readable & ((rows["score"] - rows[check]).map(decide) != "safe")).to_numpy()


def ablation(rows):
    """Switch off one check at a time: how do recall and false alarms change? (with the bootstrap interval of the change)"""
    truth = (rows["truth"] == "phishing").to_numpy()
    base = rows["verdict"].isin(["phishing", "suspicious"]).to_numpy()
    draws = list(resamples(truth, times=1000))
    result = []
    for check in CHECKS:
        without = flagged_without(rows, check)
        row = {"check": check}
        for metric, group in [("recall", truth), ("fpr", ~truth)]:
            change = without.astype(int) - base.astype(int)
            values = [change[d][group[d]].mean() for d in draws]
            low, high = pd.Series(values).quantile([0.025, 0.975])
            row[metric] = {"value": float(change[group].mean()), "low": float(low), "high": float(high)}
        result.append(row)
    return result


def measure(rows):
    flagged = rows["verdict"].isin(["phishing", "suspicious"])
    return classification(rows["truth"] == "phishing", flagged, rows["score"])


def change(metric):
    return f"{metric['value'] * 100:+.1f} ({metric['low'] * 100:+.1f} to {metric['high'] * 100:+.1f})"


def add_leakage(rows, path=None):
    """Add what the leakage check found. No saved answer = the check was not run, and the report must say so."""
    path = path or leakage.SAVED
    if not path.exists():
        return rows, False
    saved = pd.read_csv(path).rename(columns={"words": "word_count"})      # "words" is already the name of a check
    rows = rows.merge(saved[["set", "email", "word_count", "exact", "overlap", "seen"]], on=["set", "email"],
                      how="left", validate="one_to_one")
    if rows["seen"].isna().any():
        raise ValueError("saved/leakage.csv does not cover every email: run python -m sentinel.eval.leakage")
    return rows, True


def confusion(title, rows):
    verdicts = ["phishing", "suspicious", "safe", "unreadable"]
    return table(title, ["Truth", *verdicts, "Total"],
                 [[truth, *(int((group["verdict"] == v).sum()) for v in verdicts), len(group)]
                  for truth, group in rows.groupby("truth", sort=False)])


def run():
    emails = all_emails()
    parts = [emails[start::12] for start in range(12)]                  # 4 processes: the same answers, less waiting
    repeats, *scored = Parallel(n_jobs=4)([delayed(leakage.repeats_of_dev)(emails), *(delayed(score_emails)(p) for p in parts)])
    order = pd.MultiIndex.from_tuples([(e["set"], e["name"]) for e in emails])
    scored = pd.concat(scored).set_index(["set", "email"], drop=False).loc[order].reset_index(drop=True)
    rows, leakage_checked = add_leakage(scored)
    rows["like_dev"] = [s == "phishing pot (new)" and repeats[name] for s, name in zip(rows["set"], rows["email"])]
    seen = rows["seen"].astype(bool) if leakage_checked else pd.Series(False, index=rows.index)
    dev = rows["set"].isin(["phishing pot (old)", "enron"])
    new_phishing, old_normal = rows["set"] == "phishing pot (new)", rows["set"] == "enron"
    sets = {"Test: fresh emails the ML model never saw": ~dev & ~seen} if leakage_checked else {}
    sets |= {"Test: all fresh emails": ~dev,
             "Fresh phishing + old normal (Enron)": new_phishing | old_normal, "Dev: the old 700 emails": dev}
    results = dict(zip(sets, Parallel(n_jobs=4)(delayed(measure)(rows[keep]) for keep in sets.values())))

    main = table("Rules + ML model, no LLM: value (95% confidence interval)", ["", *sets],
                 [["Phishing / normal emails", *(f"{r['tp'] + r['fn']:,} / {r['fp'] + r['tn']:,}" for r in results.values())]]
                 + [[label, *(with_interval(r[name], as_percent="auc" not in name) for r in results.values())]
                    for name, label in METRICS])

    test = rows[~dev & ~seen]
    matrices = [confusion("Confusion matrix: test" + (" (unseen emails)" if leakage_checked else " (all fresh emails)"), test),
                confusion("Confusion matrix: dev (the old 700 emails)", rows[dev])]

    normal_rows, by_set = [], {}
    for name, label in [("enron", "Enron (old): only From, Subject and text"), ("easy_ham", "SpamAssassin easy_ham: full headers"),
                        ("easy_ham_2", "SpamAssassin easy_ham_2: full headers"), ("hard_ham", "SpamAssassin hard_ham: newsletters, HTML")]:
        group = rows[rows["set"] == name]
        unseen = group[~seen[group.index]]
        flagged = group["verdict"].isin(["phishing", "suspicious"])
        new_flagged = flagged[unseen.index]
        no_ml = flagged_without(group, "ml")
        by_set[name] = {"emails": len(group), "seen": int(seen[group.index].sum()) if leakage_checked else None, "fpr": float(flagged.mean()),
                        "unseen_flagged": int(new_flagged.sum()) if leakage_checked else None, "fpr_without_ml": float(no_ml.mean())}

        def share(hits, total):
            low, high = wilson(hits, total) if total else (0, 0)
            return f"{percent(hits / total)} ({hits} of {total:,}; {low * 100:.1f}-{high * 100:.1f})" if total else "n/a"
        normal_rows.append([label, share(int(flagged.sum()), len(group)),
                            *([share(int(new_flagged.sum()), len(unseen))] if leakage_checked else []),
                            share(int(no_ml.sum()), len(group))])
    normal = table("False positive rate on each set of normal emails (count; 95% interval)",
                   ["Normal emails", "All", *(["Only emails the ML model never saw"] if leakage_checked else []),
                    "All, ML model switched off"], normal_rows)

    leak = table("Were the emails in the ML model's training data?",
                 ["Emails", "Checked", "Exact copy", "50%+ of the text in one training email", "Seen (either)", "Under 8 words (only exact copies can be found)"],
                 [[name, len(g), int(g["exact"].sum()), int((g["overlap"] >= leakage.SEEN_FROM).sum()), int(g["seen"].sum()),
                   int((g["word_count"] < leakage.WORDS).sum())] for name, g in rows.groupby("set", sort=False)]) if leakage_checked else None

    test_ablation, dev_ablation = ablation(test), ablation(rows[dev])
    ablation_table = table("Switch off one check: change in percentage points (95% interval)",
                           ["Without", "Test: recall", "Test: false positives", "Dev: recall", "Dev: false positives"],
                           [[NAMES[t["check"]], change(t["recall"]), change(t["fpr"]), change(d["recall"]), change(d["fpr"])]
                            for t, d in zip(test_ablation, dev_ablation)])

    old_like, truly_new = rows[new_phishing & rows["like_dev"]], rows[new_phishing & ~rows["like_dev"]]
    new_recall = rates((truly_new["truth"] == "phishing").to_numpy(), (truly_new["verdict"] != "safe").to_numpy()
                       & (truly_new["verdict"] != "unreadable").to_numpy())[0]["recall"]
    unreadable = rows[rows["verdict"] == "unreadable"]
    changed = changed_since_freeze()
    text = [
        "**The first column is the result to quote.** Positive = phishing. Flagged = the verdict is phishing or suspicious.",
        "The rules were frozen before the first run on the fresh emails, and the test emails were picked by seed. "
        + (f"**WARNING: changed since the freeze: {', '.join(changed)}. The test is not clean any more.**" if changed
           else "The fingerprint still matches: nothing changed since."),
        "The old 700 emails are only a dev set: the rules may have been written while looking at them.",
        (f"**Leakage check:** {int(seen[~dev].sum())} of the {int((~dev).sum()):,} fresh emails were in the ML model's training data, "
         f"and {int(seen[old_normal].sum())} of the {int(old_normal.sum())} old Enron emails. The first column leaves the seen fresh emails out. "
         "The old false positive rate says little: the model was trained on almost all of those normal emails." if leakage_checked else
         "**Leakage check not run.** It needs the ML model's training file (Emails.csv, 630 MB), which was not available. So some "
         "emails, old or fresh, may have been in the training data of the ML model, and its results may be too good. The other "
         "checks are hand-written rules and can't have this problem."),
        f"{len(old_like)} of the {int(new_phishing.sum()):,} fresh phishing emails repeat the text of an old one (the same campaign). "
        f"Without them, recall is {percent(new_recall)} ({len(truly_new):,} emails).",
        f"The email reader could not open {len(unreadable)} email(s) ({int((unreadable['truth'] == 'phishing').sum())} phishing, "
        f"{int((unreadable['truth'] == 'normal').sum())} normal). They count as not flagged, so the phishing ones are missed attacks.",
        "Precision, accuracy and PR-AUC depend on the mix of emails. In a real mailbox attacks are much rarer, so precision is lower there.",
        "Limits: the SpamAssassin emails have full headers but are from 2002, before SPF, DKIM and DMARC existed, and they are in English. "
        "The phishing is newer and in many languages. So the two classes still differ in more than \"attack or not\".",
    ]
    data = {"sets": results, "normal_sets": by_set, "ablation_test": test_ablation, "ablation_dev": dev_ablation,
            "recall_without_old_campaigns": new_recall, "unreadable": len(unreadable), "rules_changed": changed,
            "leakage_checked": leakage_checked}
    return section("phishing", "1. Phishing: the rules and the ML model", text,
                   [t for t in (main, *matrices, normal, leak, ablation_table) if t], data), {"phishing_emails": rows}
