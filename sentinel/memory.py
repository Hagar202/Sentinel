"""Sentinel's memory: a small SQLite database.

results    every agent answer
actions    every next step of every result, with its own id and status (see STATUS_LABELS in results.py)
decisions  the audit trail: what a human approved or rejected, and when
"""
import json
import sqlite3
from contextlib import closing
from datetime import datetime

from . import config
from .results import action_label

VERSION = 1     # the version of the table layout, saved inside the database file


def connect():
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    if conn.execute("PRAGMA user_version").fetchone()[0] < VERSION:
        create_tables(conn)
    return conn


def create_tables(conn):
    """Make the tables. A database from before actions had ids is converted, nothing in it is lost."""
    conn.isolation_level = None                 # one transaction by hand: all of it works, or nothing changes
    conn.execute("BEGIN IMMEDIATE")
    try:
        if conn.execute("PRAGMA user_version").fetchone()[0] < VERSION:      # another request may have done it already
            old = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            for table in {"results", "decisions"} & old:
                conn.execute(f"ALTER TABLE {table} RENAME TO old_{table}")
            conn.execute("CREATE TABLE results (id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT, agent TEXT, verdict TEXT, "
                         "sender TEXT, data TEXT)")
            conn.execute("CREATE TABLE actions (id INTEGER PRIMARY KEY AUTOINCREMENT, result_id INTEGER REFERENCES results(id), "
                         "action TEXT, needs_approval INTEGER, status TEXT)")
            conn.execute("CREATE TABLE decisions (time TEXT, agent TEXT, action TEXT, decision TEXT, action_id INTEGER REFERENCES actions(id))")
            if "results" in old:
                conn.execute("INSERT INTO results (time, agent, verdict, sender, data) "
                             "SELECT time, agent, verdict, sender, data FROM old_results ORDER BY rowid")
                for result_id, data in conn.execute("SELECT id, data FROM results").fetchall():
                    add_actions(conn, result_id, json.loads(data)["actions"])
                conn.execute("DROP TABLE old_results")
            if "decisions" in old:
                for row in conn.execute("SELECT time, agent, action, decision FROM old_decisions ORDER BY rowid").fetchall():
                    convert_decision(conn, *row)
                conn.execute("DROP TABLE old_decisions")
            conn.execute(f"PRAGMA user_version = {VERSION}")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    conn.isolation_level = ""


def convert_decision(conn, time, agent, action, decision):
    """Old decisions only knew the action's text. They were about the newest result on screen at that moment."""
    found = conn.execute("SELECT a.id FROM actions a JOIN results r ON r.id = a.result_id WHERE r.agent = ? AND a.action = ? "
                         "AND a.needs_approval = 1 AND r.time <= ? ORDER BY r.time DESC, r.id DESC LIMIT 1",
                         (agent, action, time)).fetchone()
    if found:
        conn.execute("UPDATE actions SET status = ? WHERE id = ?", (decision, found[0]))
    conn.execute("INSERT INTO decisions VALUES (?, ?, ?, ?, ?)", (time, agent, action, decision, found[0] if found else None))


def add_actions(conn, result_id, actions):
    """Save the actions of one result. Returns their new ids."""
    return [conn.execute("INSERT INTO actions (result_id, action, needs_approval, status) VALUES (?, ?, ?, ?)",
                         (result_id, a["action"], a["needs_approval"],
                          a.get("status") or ("pending" if a["needs_approval"] else "suggested"))).lastrowid for a in actions]


# ---------- Results ----------
def save(result, sender=""):
    """Save a result. It gets an id, and so does each of its actions."""
    with closing(connect()) as conn, conn:
        result["id"] = conn.execute("INSERT INTO results (time, agent, verdict, sender, data) VALUES (?, ?, ?, ?, ?)",
                                    (result["time"], result["agent"], result["verdict"], sender,
                                     json.dumps(result, ensure_ascii=False))).lastrowid
        for action, action_id in zip(result["actions"], add_actions(conn, result["id"], result["actions"])):
            action["id"] = action_id


def times_seen(sender):
    """How many times was this sender reported as phishing before?"""
    with closing(connect()) as conn:
        return conn.execute("SELECT COUNT(*) FROM results WHERE sender = ? AND verdict = 'phishing'", (sender,)).fetchone()[0]


def load_results(where="", values=()):
    """Saved results, with the status every action has NOW."""
    with closing(connect()) as conn:
        rows = conn.execute(f"SELECT id, data FROM results {where}", values).fetchall()
        actions = {}
        for action_id, result_id, text, approval, status in conn.execute(
                "SELECT id, result_id, action, needs_approval, status FROM actions ORDER BY id"):
            actions.setdefault(result_id, []).append({"id": action_id, "action": text, "needs_approval": bool(approval),
                                                      "status": status, "label": action_label(status)})
    return [{**json.loads(data), "id": result_id, "actions": actions.get(result_id, [])} for result_id, data in rows]


def todays_results():
    return load_results("WHERE time LIKE ? ORDER BY id", (datetime.now().strftime("%Y-%m-%d") + "%",))


def all_results():
    return load_results("ORDER BY time DESC, id DESC")


# ---------- Actions ----------
def set_status(action, status):
    """Write down what really happened with an action (for example: the email was sent)."""
    action.update(status=status, label=action_label(status))
    if "id" in action:
        with closing(connect()) as conn, conn:
            conn.execute("UPDATE actions SET status = ? WHERE id = ?", (status, action["id"]))


def pending_actions():
    """EVERY action that still waits for a human, from all results, newest first."""
    return [{"id": a["id"], "result_id": r["id"], "time": r["time"], "agent": r["agent"], "verdict": r["verdict"],
             "title": r["title"], "action": a["action"]}
            for r in all_results() for a in r["actions"] if a["status"] == "pending"]


def decide_action(action_id, decision):
    """Approve or reject ONE action. Returns "ok", "missing" or "not pending"."""
    with closing(connect()) as conn, conn:
        changed = conn.execute("UPDATE actions SET status = ? WHERE id = ? AND status = 'pending'", (decision, action_id)).rowcount
        row = conn.execute("SELECT r.agent, a.action FROM actions a JOIN results r ON r.id = a.result_id WHERE a.id = ?",
                           (action_id,)).fetchone()
        if not changed:
            return "not pending" if row else "missing"
        conn.execute("INSERT INTO decisions VALUES (?, ?, ?, ?, ?)",
                     (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), *row, decision, action_id))
    return "ok"


def decisions():
    """The audit trail, newest first."""
    with closing(connect()) as conn:
        rows = conn.execute("SELECT d.time, d.agent, d.action, d.decision, d.action_id, r.data FROM decisions d "
                            "LEFT JOIN actions a ON a.id = d.action_id LEFT JOIN results r ON r.id = a.result_id "
                            "ORDER BY d.time DESC, d.rowid DESC").fetchall()
    return [{"time": t, "agent": agent, "action": action, "decision": decision, "action_id": action_id,
             "title": json.loads(data)["title"] if data else "", "label": action_label(decision)}
            for t, agent, action, decision, action_id, data in rows]
