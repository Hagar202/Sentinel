"""Ask the real LLM and save every answer, so EVALUATION.md can be made again without a key.

    python -m sentinel.eval.llm_run router      40 labelled events
    python -m sentinel.eval.llm_run rag         33 labelled questions
    python -m sentinel.eval.llm_run agent       up to 50 phishing + 50 normal fresh emails, about 20 minutes

One Gemini model answers everything. In the app a failed call silently moves to a backup (another model, keywords, the
rules). Here that is an error, and it is written down: otherwise we would measure the backup without knowing it.
Interrupted? Run it again: finished items are kept.
"""
import re
import sys
import tempfile
import time
from pathlib import Path

import pandas as pd
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.rate_limiters import InMemoryRateLimiter

from .. import config, knowledge, llm, orchestrator
from ..phishing_agent import analyze_email
from . import emails, leakage

LABELS, SAVED = Path(__file__).parent / "labels", Path(__file__).parent / "saved"
CALLS_PER_MINUTE = 14          # just under the 15 per minute that Gemini Lite allows for free
SAMPLE, SEED, MINUTES = 50, 42, 20
TRIES = 3                      # a busy model or a full minute: wait and try the same item again


class Pace(InMemoryRateLimiter):
    """The pause between calls. It remembers how long we waited, so the pauses don't count as the agent's time."""
    waited = 0.0

    def acquire(self, *, blocking=True):
        start = time.time()
        got = super().acquire(blocking=blocking)
        self.waited += time.time() - start
        return got


class Watch(BaseCallbackHandler):
    """Which model really answered, how many calls, and the last error."""
    def __init__(self):
        self.models, self.calls, self.error = set(), 0, ""

    def on_llm_end(self, response, **_):
        self.calls += 1
        self.models.add(response.generations[0][0].message.response_metadata.get("model_name", "?"))

    def on_llm_error(self, error, **_):
        self.calls += 1
        text = str(error).replace(config.GOOGLE_API_KEY or "-", "***")
        self.error = re.sub(r"\s+", " ", f"{type(error).__name__}: {text}")[:600]


def gemini_only():
    """The app's own Gemini Lite (same settings), without its backups, with a pause before every call."""
    model = next(m for m in llm.models_in(llm.get_llm()) if str(getattr(m, "model", "")).endswith(config.GEMINI_BACKUP_MODEL))
    pace, watch = Pace(requests_per_second=CALLS_PER_MINUTE / 60, max_bucket_size=1), Watch()
    model.rate_limiter, model.callbacks = pace, [watch]
    return model, pace, watch


def daily_limit(error):
    return "PerDay" in error or "per day" in error.lower()


def save(rows, name):
    pd.DataFrame(rows).to_csv(SAVED / f"{name}.csv", index=False, lineterminator="\n", encoding="utf-8")


def finished(name):
    path = SAVED / f"{name}.csv"
    return pd.read_csv(path, keep_default_na=False).to_dict("records") if path.exists() else []


def run_router():
    model, _, watch = gemini_only()
    rows = finished("llm_router")
    for event in pd.read_csv(LABELS / "router_events.csv").iloc[len(rows):].itertuples():
        for _ in range(TRIES):
            answer = orchestrator.route_event({"text": event.text}, llm=model)
            if answer["route_reason"].startswith("LLM router:"):
                break
            time.sleep(30)
        by_llm = answer["route_reason"].startswith("LLM router:")
        rows.append({"id": event.id, "llm": answer["agent"] if by_llm else "error",
                     "keywords": orchestrator.keyword_route(event.text)[0],
                     "reason": answer["route_reason"].removeprefix("LLM router: ") if by_llm else watch.error,
                     "model": "+".join(sorted(watch.models))})
        save(rows, "llm_router")
        print(event.id, event.agent, rows[-1]["llm"], rows[-1]["keywords"], flush=True)


def title(chunk):
    return f"{chunk['source']} / {chunk['text'].splitlines()[0].removeprefix('## ')}"


def run_rag():
    if knowledge.vector_store() is None:
        sys.exit("No vectors (key or quota problem): this would measure the keyword search. Stopped.")
    rows = finished("llm_rag")
    for question in pd.read_csv(LABELS / "rag_questions.csv").iloc[len(rows):].itertuples():
        for _ in range(TRIES):
            found = knowledge.search_knowledge(question.question, k=2)
            if found and isinstance(found[0]["score"], float):       # the keyword backup counts words: a whole number
                break
            time.sleep(30)
        else:
            sys.exit(f"Question {question.id}: only the keyword backup answered. Stopped; run again later.")
        words = knowledge.keyword_search(question.question, k=2) + [None, None]
        rows.append({"id": question.id, "first": title(found[0]), "second": title(found[1]),
                     "score_first": round(found[0]["score"], 4), "score_second": round(found[1]["score"], 4),
                     "keywords_first": title(words[0]) if words[0] else "", "keywords_second": title(words[1]) if words[1] else ""})
        save(rows, "llm_rag")
        print(question.id, "|", question.document, question.section, "->", rows[-1]["first"], flush=True)
        time.sleep(1)


def agent_sample():
    """A random sample of the fresh emails the ML model never saw: one phishing, one normal, one phishing ...
    So if the free limit stops the run early, what is finished is still a balanced random sample."""
    seen = pd.read_csv(leakage.SAVED)
    seen = set(zip(seen[seen["seen"]]["set"], seen[seen["seen"]]["email"]))
    fresh = pd.DataFrame([e for e in emails.test_emails() if (e["set"], e["name"]) not in seen])
    groups = [fresh[fresh["truth"] == truth].sample(SAMPLE, random_state=SEED).to_dict("records") for truth in ("phishing", "normal")]
    return [email for pair in zip(*groups) for email in pair]


def run_agent():
    model, pace, watch = gemini_only()
    config.DB_PATH = Path(tempfile.mkdtemp()) / "empty.db"            # no memory of earlier reports: every email starts equal
    if knowledge.vector_store() is None:
        sys.exit("No vectors for the policy search. Stopped.")
    rows = finished("llm_agent")
    stop = time.time() + MINUTES * 60
    for email in agent_sample()[len(rows):]:
        if time.time() > stop:
            print("Time is up.")
            break
        row = {"set": email["set"], "email": email["name"], "truth": email["truth"]}
        for attempt in range(1, TRIES + 1):
            watch.calls, watch.error, watch.models, pace.waited = 0, "", set(), 0.0
            start = time.time()
            try:
                result = analyze_email(email["raw"], use_llm=False, remember=False)
                rules_seconds = time.time() - start
                start = time.time()
                result = analyze_email(email["raw"], llm=model, remember=False)
            except Exception as error:                                # the email reader can't open it: nobody flags it
                row.update(rules="unreadable", llm="unreadable", final="unreadable", error=type(error).__name__)
                break
            row.update(rules=result["extra"]["rules_verdict"], llm=result["extra"].get("llm_verdict", "error"),
                       final=result["verdict"], score=result["score"], tools=len(result["steps"]), calls=watch.calls,
                       rules_seconds=round(rules_seconds, 4), seconds=round(time.time() - start - pace.waited, 2),
                       attempts=attempt, model="+".join(sorted(watch.models)), error="")
            if row["llm"] != "error":
                break
            row["error"] = watch.error or result["summary"][-200:]
            if daily_limit(watch.error):
                sys.exit(f"The free daily limit is reached after {len(rows)} emails: {watch.error}")
            time.sleep(30)
        rows.append(row)
        save(rows, "llm_agent")
        print(len(rows), row["truth"], row["rules"], row["llm"], row["final"], row.get("seconds"), row["error"][:200], flush=True)


if __name__ == "__main__":
    {"router": run_router, "rag": run_rag, "agent": run_agent}[sys.argv[1]]()
