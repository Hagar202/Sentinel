"""One result, four shapes: EVALUATION.md (for people), results.json (for the web app), CSV files (for checking)."""
import json

from .. import config

FOLDER = config.ROOT / "evaluation"
MARKDOWN = config.ROOT / "EVALUATION.md"


def section(id, title, text, tables, data):
    """text = short paragraphs, tables = [table(...)], data = the raw numbers."""
    return {"id": id, "title": title, "text": text, "tables": tables, "data": data}


def table(title, columns, rows):
    return {"title": title, "columns": columns, "rows": [[str(cell) for cell in row] for row in rows]}


def cell(text):
    return text.replace("|", "\\|").replace("\n", " ")


def to_markdown(sections, intro):
    lines = ["# Sentinel: evaluation", "",
             "*Made by `python -m sentinel.eval`. Do not edit by hand: run the command again.*", ""]
    lines += [f"- {line}" for line in intro] + [""]
    for part in sections:
        lines += [f"## {part['title']}", ""]
        for t in part["tables"]:
            lines += [f"**{t['title']}**", "", "| " + " | ".join(map(cell, t["columns"])) + " |",
                      "|" + " --- |" * len(t["columns"])]
            lines += ["| " + " | ".join(map(cell, row)) + " |" for row in t["rows"]] + [""]
        lines += [f"- {line}" for line in part["text"]] + [""]
    return "\n".join(lines).rstrip() + "\n"


def write(sections, intro, csv_files):
    """csv_files = {"name": DataFrame}: the answer for every single item, so anybody can check the totals."""
    FOLDER.mkdir(exist_ok=True)
    MARKDOWN.write_text(to_markdown(sections, intro), encoding="utf-8", newline="\n")
    (FOLDER / "results.json").write_text(json.dumps({"intro": intro, "sections": sections}, indent=1, ensure_ascii=False)
                                         + "\n", encoding="utf-8", newline="\n")
    for name, rows in csv_files.items():
        rows.to_csv(FOLDER / f"{name}.csv", index=False, lineterminator="\n")
