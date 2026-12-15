"""Turn results into emails, and send them (or save them in data/outbox when DRY_RUN is on).

Security: titles, reasons and LLM answers can contain text from an attacker's email, so everything goes through safe().
"""
import re
import secrets
import smtplib
from collections import Counter
from datetime import datetime
from email.message import EmailMessage
from html import escape

from . import config, memory
from .llm import get_llm, text_of

COLORS = {"phishing": "#dc2626", "critical": "#dc2626", "suspicious": "#d97706", "warning": "#d97706",
          "safe": "#16a34a", "ok": "#16a34a"}


def hide_emails(text):
    """Privacy: ahmed.hassan.ceo@gmail.com -> ***@gmail.com"""
    return re.sub(r"[\w.+-]+@", "***@", text)


def safe(text):
    """Text for an HTML page: '<script>' is shown as text and never runs."""
    return escape(str(text))


def alert_email(result):
    subject = f"[Sentinel] {result['verdict'].upper()}: {result['title']}"
    findings = "".join(f"<li>{safe(hide_emails(f['reason']))} ({f['points']:+d})</li>" for f in result["findings"])
    actions = "".join(f"<li>{safe(a['action'])}{' (needs approval)' if a['needs_approval'] else ''}</li>"
                      for a in result["actions"])
    status = result.get("extra", {}).get("status_update", "")
    html = f"""
    <h2 style="color:{COLORS[result['verdict']]}">{safe(result['verdict'].upper())}: {safe(result['title'])}</h2>
    <p><b>Agent:</b> {safe(result['agent'])} &nbsp; <b>Decided by:</b> {safe(result.get('decided_by', 'rules'))} &nbsp;
       <b>Evidence points:</b> {result['score']} &nbsp; <b>Tools used:</b> {len(result.get('steps', []))}</p>
    <p>{safe(hide_emails(result['summary']))}</p>{f"<p><i>{safe(hide_emails(status))}</i></p>" if status else ""}
    <h3>Why</h3><ul>{findings}</ul>
    <h3>Next steps</h3><ul>{actions}</ul>"""
    return subject, html


def what_happened(results):
    """Counted by code, so it is right whatever the LLM writes."""
    count = Counter(action["status"] for r in results for action in r["actions"])

    def many(status, word):
        return f"{count[status]} {word}{'' if count[status] == 1 else 's'}"

    return (f"{many('email_sent', 'email')} sent, {many('email_saved', 'email')} saved in the outbox (not sent), "
            f"{many('pending', 'action')} waiting for approval, {count['approved']} approved (not executed), {count['rejected']} rejected.")


def daily_brief(use_llm=True):
    """Today's results for management. With an LLM, it also writes a short executive summary."""
    results = memory.todays_results()
    urgent = [r for r in results if r["verdict"] in ["phishing", "critical"]]
    subject = f"[Sentinel] Daily brief {datetime.now():%Y-%m-%d}: {len(urgent)} urgent items"
    rows = "".join(f"<li style='color:{COLORS.get(r['verdict'], '#000')}'>{safe(r['verdict'].upper())} | {safe(r['agent'])} | "
                   f"{safe(r['title'])}</li>" for r in results)
    intro = f"<p>{len(results)} events today. {what_happened(results)}</p>"

    llm = get_llm() if use_llm and results else None
    if llm:
        try:
            lines = "\n".join(f"- {r['agent']}: {r['verdict']} - {r['title']} - {r['summary'][:300]}\n"
                              + "\n".join(f"    * {a['action']}: {a['label']}" for a in r["actions"]) for r in results[-15:])
            prompt = ("You are Sentinel. Write a short daily brief for the company's management (4 sentences, plain English): "
                      "the most urgent problems first, then what needs their decision.\n"
                      "The text after each action (*) is the only truth about it. 'Suggested', 'Waiting for approval' and "
                      "'not executed' mean it was NOT done. Never say that something was done, sent, blocked or fixed "
                      "unless its text says so.\n"
                      f"In total: {what_happened(results)}\n" + lines)
            intro = f"<p>{safe(hide_emails(text_of(llm.invoke(prompt))))}</p>" + intro
        except Exception as error:
            intro += f"<p><i>(LLM not used: {type(error).__name__})</i></p>"
    html = f"<h2>Sentinel daily brief</h2>{intro}<ul>{rows}</ul>"
    return subject, html


def send_email(to, subject, html):
    if config.DRY_RUN or not config.SMTP_USER:
        config.OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
        path = config.OUTBOX_DIR / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{secrets.token_hex(4)}.html"     # the random part keeps two emails of the same instant apart
        path.write_text(f"<p>To: {safe(to)}<br>Subject: {safe(subject)}</p>{html}", encoding="utf-8")
        return f"saved to outbox: {path.name}"

    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = config.SMTP_USER, to, subject
    msg.set_content("Please open this email in an HTML email app.")
    msg.add_alternative(html, subtype="html")
    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.starttls()
        server.login(config.SMTP_USER, config.SMTP_PASSWORD)
        server.send_message(msg)
    return f"sent to {to}"
