"""The report of what the LLM did: router, RAG and phishing agent. It reads the saved answers of llm_run.py (no LLM call)."""
import pandas as pd

from .llm_run import LABELS, SAMPLE, SAVED, SEED
from .phishing import METRICS
from .report import section, table
from .stats import classification, mcnemar, percent, wilson, with_interval

AGENTS = ["phishing", "incident", "cost", "voc"]
METHODS = [("rules", "Rules + ML model"), ("llm", "LLM agent alone"), ("final", "LLM agent + guardrail (Sentinel)")]
SHOWN = [m for m in METRICS if m[0] in ("recall", "fpr", "precision", "accuracy")]


def share(hits, total):
    """27 of 30: 90.0% (74.4-96.5)"""
    low, high = wilson(hits, total)
    return f"{hits} of {total}: {percent(hits / total)} ({low * 100:.1f}-{high * 100:.1f})"


def p_value(test):
    return "p < 0.001" if test["p_value"] < 0.001 else f"p = {test['p_value']:.3f}"


def router_part():
    rows = pd.read_csv(LABELS / "router_events.csv", keep_default_na=False).merge(pd.read_csv(SAVED / "llm_router.csv"), on="id")
    groups = [("All events", rows), ("English", rows[rows["language"] == "en"]), ("Arabic", rows[rows["language"] == "ar"]),
              ("Tricky", rows[rows["tricky"] == 1]), ("Not tricky", rows[rows["tricky"] == 0])]
    right = {m: rows[m] == rows["agent"] for m in ("llm", "keywords")}
    tables = [table("Router: right agent chosen (95% confidence interval)", ["Events", "LLM router", "Keyword router (offline)"],
                    [[name, *(share(int(right[m][g.index].sum()), len(g)) for m in ("llm", "keywords"))] for name, g in groups])]
    for method, name in [("llm", "LLM router"), ("keywords", "keyword router")]:
        guesses = AGENTS + (["error"] if (rows[method] == "error").any() else [])
        tables.append(table(f"Confusion table: {name} (rows = right agent, columns = chosen agent)", ["Right agent", *guesses],
                            [[a, *(int(((rows["agent"] == a) & (rows[method] == g)).sum()) for g in guesses)] for a in AGENTS]))
    test = mcnemar(right["llm"], right["keywords"])
    text = [f"**Router: {len(rows)} short events, hand-written for this test** ({len(rows) // 4} per agent, {(rows['language'] == 'ar').sum()} in "
            f"Arabic, {rows['tricky'].sum()} tricky). They are not messages of real users, and their writer knew the agents and the keyword "
            f"list. So this small set can't show how the router does on real messages. The labels were committed before the first run.",
            f"McNemar test, LLM vs keywords: only the LLM is right on {test['only_first']} events, only the keywords on "
            f"{test['only_second']}; {p_value(test)}."]
    data = {m: {"right": int(right[m].sum()), "total": len(rows)} for m in right}
    return tables, text, data, rows


def rag_part():
    rows = pd.read_csv(LABELS / "rag_questions.csv", keep_default_na=False)
    rows = rows.merge(pd.read_csv(SAVED / "llm_rag.csv", keep_default_na=False), on="id")
    rows["right"] = rows["document"] + " / " + rows["section"]
    known, unknown = rows[rows["document"] != "none"], rows[rows["document"] == "none"]
    data, lines = {}, []
    for name, first, second in [("search_knowledge (Gemini vectors + FAISS)", "first", "second"),
                                ("Offline backup (shared words)", "keywords_first", "keywords_second")]:
        at_1 = known[first] == known["right"]
        at_2 = at_1 | (known[second] == known["right"])
        data[first] = {"recall_at_1": int(at_1.sum()), "recall_at_2": int(at_2.sum()), "total": len(known)}
        lines.append([name, share(int(at_1.sum()), len(known)), share(int(at_2.sum()), len(known))])
    missed = known[known["first"] != known["right"]]
    lowest = known["score_first"].min()
    tables = [table("RAG: is the right policy section found? (95% confidence interval)",
                    ["Search", "Recall@1 (it is the first result)", "Recall@2 (it is in the first two)"], lines),
              table("RAG: questions where the first result is wrong", ["Question", "Right section", "First result", "Second result"],
                    missed[["question", "right", "first", "second"]].values.tolist()),
              table("RAG: questions with NO answer in the policies", ["Question", "What it returns anyway", "Similarity"],
                    [[r.question, r.first, f"{r.score_first:.3f}"] for r in unknown.itertuples()])]
    text = [f"**RAG: {len(known)} questions, two for each of the 15 policy sections, plus {len(unknown)} without an answer, all hand-written "
            "for this test** by somebody who had read the policies. English only. A small set on 3 short documents: with more documents "
            "the search is harder. The agents use only the first result, so Recall@1 is the number that matters.",
            f"The search has no \"I don't know\": it always returns the closest section. The unanswerable questions got a similarity of "
            f"{unknown['score_first'].min():.3f}-{unknown['score_first'].max():.3f}; the lowest one of an answerable question is {lowest:.3f}."]
    data["unanswerable"] = unknown[["question", "first", "score_first"]].to_dict("records")
    return tables, text, data, rows.drop(columns="right")


def agent_part():
    rows = pd.read_csv(SAVED / "llm_agent.csv", keep_default_na=False)
    done = rows[rows["llm"] != "error"].copy()
    truth = done["truth"] == "phishing"
    results, lines, verdicts = {}, [], []
    seconds = {"rules": pd.to_numeric(done["rules_seconds"]), "llm": pd.to_numeric(done["seconds"])}
    seconds["final"] = seconds["llm"]
    for key, name in METHODS:
        flagged = done[key].isin(["phishing", "suspicious"])
        results[key] = classification(truth, flagged, flagged.astype(float))
        results[key]["seconds"] = float(seconds[key].mean())
        lines.append([name, *(with_interval(results[key][m]) for m, _ in SHOWN), f"{results[key]['seconds']:.2f} s"])
        verdicts += [[name, t, *(int(((done["truth"] == t) & (done[key] == v)).sum()) for v in ("phishing", "suspicious", "safe", "unreadable"))]
                     for t in ("phishing", "normal")]
    tables = [table(f"Phishing agent on the same {len(done)} fresh emails ({truth.sum()} phishing + {(~truth).sum()} normal): value (95% confidence interval)",
                    ["Method", *(label for _, label in SHOWN), "Average time per email"], lines),
              table("Verdicts", ["Method", "Truth", "phishing", "suspicious", "safe", "unreadable"], verdicts)]

    right = {key: (done[key].isin(["phishing", "suspicious"]) == truth) for key, _ in METHODS}
    tests = {}
    for key, name in METHODS[1:]:
        for kind, group in [("phishing", truth), ("normal", ~truth)]:
            tests[f"{key}_{kind}"] = mcnemar(right[key][group], right["rules"][group])

    def compared(key, kind):
        t = tests[f"{key}_{kind}"]
        return f"on the {kind} emails it is right where the rules are wrong {t['only_first']} times, and the other way round {t['only_second']} times ({p_value(t)})"

    failed = len(rows) - len(done)
    models = sorted(set("+".join(done["model"]).split("+")) - {""})
    text = [f"**LLM agent: {len(rows)} of the {2 * SAMPLE} planned emails were tried, {len(done)} finished**, {failed} failed (they are left out of all three "
            f"methods). Random sample of the fresh test emails, seed {SEED}, without the emails that were in the ML model's training data.",
            f"Same emails, compared with the rules (McNemar test). LLM agent alone: {compared('llm', 'phishing')}; {compared('llm', 'normal')}.",
            f"LLM agent + guardrail: {compared('final', 'phishing')}; {compared('final', 'normal')}. The guardrail can only make a verdict "
            "stricter, so it also brings back the false alarms of the rules.",
            f"The model was {', '.join(models)} (`gemini-flash-lite-latest`, the backup model of the app), because the main model "
            "`gemini-flash-latest` answered \"503, high demand\" on all 6 trial calls that day. The other backups were off, so nothing else answered. "
            "The main model can give other results. The router test used the same model.",
            "Time = without the pauses for the free rate limit. One run, temperature 0, on one day: a second run can differ a little."]
    return tables, text, {"tried": len(rows), "finished": len(done), "methods": results, "mcnemar": tests}, rows


def run():
    parts = {"router": router_part(), "rag": rag_part(), "agent": agent_part()}
    return (section("llm", "4. With the LLM: router, RAG and phishing agent (small tests)", [t for p in parts.values() for t in p[1]],
                    [t for p in parts.values() for t in p[0]], {name: p[2] for name, p in parts.items()}),
            {f"llm_{name}": p[3] for name, p in parts.items()})
