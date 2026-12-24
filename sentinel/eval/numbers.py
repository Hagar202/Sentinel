"""Incident and Cost agents: are their numbers and severities right?

The truth is counted here a second time, in plain Python, straight from the raw files. It shares no code with the agents,
so the same mistake can't hide in both. The severity each case should get is written by hand from the company documents.
"""
import csv
import re
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import median

import pandas as pd

from .. import config, cost_agent, incident_agent
from .report import section, table

SSH, WEB = incident_agent.SSH_LOG, incident_agent.WEB_LOG
ATTACKER = "183.62.140.253"                      # the IP that failed the most in the real log
QUIET_SSH = ["Dec 10 12:00:0{} LabSZ sshd[1]: Accepted publickey for deploy from 10.0.0.5 port 4000{} ssh2".format(i, i) for i in range(5)]
GOOD_WEB = [f"[Sun Dec 04 10:{m:02} 2005] [notice] jk2_init() Found child {m} in scoreboard slot 6" for m in range(10, 60)]
GOOD_WEB = [line.replace(" 2005]", ":00 2005]") for line in GOOD_WEB]


def failed(user, ip, second):
    return f"Dec 10 12:{second // 60:02}:{second % 60:02} LabSZ sshd[2]: Failed password for {user} from {ip} port 5000 ssh2"


def accepted(user, ip):
    return f"Dec 10 12:30:00 LabSZ sshd[3]: Accepted password for {user} from {ip} port 5001 ssh2"


def incident_cases():
    """(name, SSH lines, web lines, what a person reported, the severity in the runbook)"""
    real_ssh = SSH.read_text(encoding="utf-8", errors="replace").splitlines()
    real_web = WEB.read_text(encoding="utf-8", errors="replace").splitlines()
    stopped = "[Sun Dec 04 11:30:00 2005] [notice] caught SIGTERM, shutting down"
    started = "[Sun Dec 04 11:31:00 2005] [notice] Apache/2.0.49 configured -- resuming normal operations"
    slow_attack = [failed(user, "203.0.113.9", i * 8) for i, user in enumerate(["root", "admin", "test", "oracle", "guest"] * 3)]
    typos = [failed("sara", "10.0.0.7", i * 5) for i in range(3)] + [accepted("sara", "10.0.0.7")]
    return [
        ("The real logs", real_ssh, real_web, "", "warning"),
        ("Real logs, then the top attacker logs in", real_ssh + [accepted("root", ATTACKER)], real_web, "", "critical"),
        ("Real logs, then an employee logs in", real_ssh + [accepted("sara", "10.0.0.7")], real_web, "", "warning"),
        ("Real SSH attack, healthy website", real_ssh, GOOD_WEB, "", "warning"),
        ("Quiet SSH, real website errors", QUIET_SSH, real_web, "", "warning"),
        ("Everything quiet", QUIET_SSH, GOOD_WEB, "", "ok"),
        ("An employee mistypes the password 3 times", QUIET_SSH + typos, GOOD_WEB, "", "ok"),
        ("15 failed logins from one IP, then it gets in", QUIET_SSH + slow_attack + [accepted("test", "203.0.113.9")], GOOD_WEB, "", "critical"),
        ("The web server stopped", QUIET_SSH, GOOD_WEB + [stopped], "", "critical"),
        ("The web server was restarted", QUIET_SSH, GOOD_WEB + [stopped, started], "", "ok"),
        ("Quiet logs, report: the website is down", QUIET_SSH, GOOD_WEB, "The website is down for all our customers", "critical"),
        ("Quiet logs, report in Arabic: customer data leaked", QUIET_SSH, GOOD_WEB, "بيانات العملاء اتسربت على النت", "critical"),
        ("Quiet logs, report: no data was leaked", QUIET_SSH, GOOD_WEB, "Weekly check done. No customer data was leaked.", "ok"),
    ]


def incident_truth(ssh_lines, web_lines):
    """Counted line by line. "message repeated 5 times: [ Failed password ...]" is 5 failed logins."""
    per_ip, users, errors, lines, minutes = Counter(), set(), 0, 0, Counter()
    for line in ssh_lines:
        if "Failed password for" in line:
            repeated = re.search(r"message repeated (\d+) times", line)
            per_ip[line.split(" from ")[-1].split()[0]] += int(repeated.group(1)) if repeated else 1
        elif "]: Invalid user" in line and "input_userauth" not in line:
            users.add(line.split("Invalid user ")[1].rsplit(" from ", 1)[0].strip())
    for line in web_lines:
        if line.startswith("["):
            lines += 1
            if "] [error] " in line:
                errors += 1
                minutes[line[1:17]] += 1
    return {"failed logins": sum(per_ip.values()), "different IPs": len(per_ip),
            "top attacker": per_ip.most_common(1)[0][0] if per_ip else "-",
            "tries of the top attacker": max(per_ip.values(), default=0),
            "brute-force IPs (20+ tries)": sum(n >= 20 for n in per_ip.values()), "unknown usernames": len(users),
            "web errors": errors, "web log lines": lines, "errors in the worst minute": max(minutes.values(), default=0)}


def incident_numbers(ssh, web):
    """The same numbers as the agent's tools compute them (these are what the LLM reads)."""
    tools = {t.name: t for t in incident_agent.make_tools(ssh, web)}
    logins, web_text = tools["failed_logins"].invoke({"top_n": 1}), tools["web_errors"].invoke({})
    total, ips = re.match(r"(\d+) failed logins from (\d+) IPs", logins).groups()
    top = re.search(r"Top: (\S+) \((\d+)\)", logins)
    attackers = re.search(r"\((\d+) IPs with|ATTACKER", tools["attacker_logins"].invoke({}))
    errors, lines = re.match(r"(\d+) errors in (\d+) log lines", web_text).groups()
    worst = re.search(r"Worst minutes: .*?\((\d+)\)", tools["error_spikes"].invoke({"top_n": 1}))
    per_ip = ssh[ssh["event"] == "failed login"]["ip"].value_counts()
    return {"failed logins": int(total), "different IPs": int(ips), "top attacker": top.group(1) if top else "-",
            "tries of the top attacker": int(top.group(2)) if top else 0,
            "brute-force IPs (20+ tries)": int(attackers.group(1)) if attackers.group(1) else int((per_ip >= 20).sum()),
            "unknown usernames": int(tools["guessed_usernames"].invoke({}).split()[0]),
            "web errors": int(errors), "web log lines": int(lines), "errors in the worst minute": int(worst.group(1)) if worst else 0}


def read_case(ssh_lines, web_lines):
    """Through the agent's own log readers, like real files."""
    with tempfile.TemporaryDirectory() as folder:
        ssh, web = Path(folder) / "ssh.log", Path(folder) / "web.log"
        ssh.write_text("\n".join(ssh_lines), encoding="utf-8")
        web.write_text("\n".join(web_lines), encoding="utf-8")
        return incident_agent.read_ssh_log(ssh), incident_agent.read_web_log(web)


def run_incident():
    rows, numbers = [], []
    for name, ssh_lines, web_lines, report, expected in incident_cases():
        ssh, web = read_case(ssh_lines, web_lines)
        got = incident_agent.analyze_incident(ssh, web, report=report, use_llm=False, remember=False)["verdict"]
        rows.append({"case": name, "expected": expected, "got": got, "right": got == expected})
        truth, agent = incident_truth(ssh_lines, web_lines), incident_numbers(ssh, web)
        numbers += [{"case": name, "number": n, "truth": truth[n], "agent": agent[n], "right": truth[n] == agent[n]} for n in truth]
    return pd.DataFrame(rows), pd.DataFrame(numbers)


# ---------- Cost ----------
def saved_prices():
    with open(config.KNOWLEDGE_DIR / "model_prices.csv", encoding="utf-8") as file:
        return {row["model"]: (float(row["input_price"]), float(row["output_price"])) for row in csv.DictReader(file)}


def cost_truth():
    """Monthly cost per model = tokens x price / hours in the trace x 720 hours. Counted request by request."""
    tokens_in = tokens_out = requests = long = 0
    first, last, short_answers = None, None, []
    for feature, path in cost_agent.TRACES.items():
        with open(path, encoding="utf-8-sig") as file:
            for row in csv.DictReader(file):
                time = datetime.fromisoformat(row["TIMESTAMP"][:26])           # microseconds are enough
                first, last = min(first or time, time), max(last or time, time)
                tokens_in, tokens_out = tokens_in + int(row["ContextTokens"]), tokens_out + int(row["GeneratedTokens"])
                requests, long = requests + 1, long + (int(row["ContextTokens"]) > 4000)
                if feature == "code_assistant":
                    short_answers.append(int(row["GeneratedTokens"]))
    hours = (last - first).total_seconds() / 3600
    monthly = {model: (tokens_in * price_in + tokens_out * price_out) / 1e6 / hours * 720
               for model, (price_in, price_out) in saved_prices().items()}
    return monthly, {"requests": requests, "long prompts": long, "median answer of the code assistant": median(short_answers)}


def policy_severity(monthly, budget):
    """knowledge/ai_cost_policy.md: above 80% of the budget = warning, above 100% = critical."""
    return "critical" if monthly > budget else "warning" if monthly > 0.8 * budget else "ok"


def run_cost():
    """Always the saved price list, so the result is the same tomorrow."""
    monthly, facts = cost_truth()
    prices = pd.read_csv(config.KNOWLEDGE_DIR / "model_prices.csv")
    usage = cost_agent.load_usage()
    hours = (usage["time"].max() - usage["time"].min()).total_seconds() / 3600
    rows, numbers = [], []
    live_prices, budget = cost_agent.load_prices, config.AI_MONTHLY_BUDGET
    cost_agent.load_prices = lambda: (prices, "saved copy")
    try:
        cases = [(model, budget) for model in monthly]                          # every model with today's budget
        cases += [("gpt-4o", round(monthly["gpt-4o"] / share)) for share in (0.70, 0.90, 1.10)]   # and every budget zone
        for model, limit in cases:
            config.AI_MONTHLY_BUDGET = limit
            got = cost_agent.analyze_costs(usage, model, use_llm=False, remember=False)["verdict"]
            expected = policy_severity(monthly[model], limit)
            rows.append({"case": f"{model}, budget ${limit:,.0f} ({monthly[model] / limit:.0%} used)", "expected": expected,
                         "got": got, "right": got == expected})
        tools = {t.name: t for t in cost_agent.make_tools(usage.assign(cost=cost_agent.cost_of(usage, "gpt-4o", prices)),
                                                          "gpt-4o", prices, hours)}
        for model, truth in monthly.items():
            agent = re.search(r"\$([\d,]+)/month", tools["monthly_cost"].invoke({"on_model": model})).group(1)
            numbers.append({"case": model, "number": "monthly cost ($)", "truth": f"{truth:,.0f}", "agent": agent})
        code, long = tools["feature_usage"].invoke({"feature": "code_assistant"}), tools["long_prompts"].invoke({})
        everything = tools["feature_usage"].invoke({"feature": "all"})
        agent_facts = {"requests": re.search(r"all: ([\d,]+) requests", everything).group(1),
                       "long prompts": re.match(r"([\d,]+) requests", long).group(1),
                       "median answer of the code assistant": re.search(r"median output (\d+)", code).group(1)}
        numbers += [{"case": "all traffic", "number": n, "truth": f"{v:,.0f}", "agent": agent_facts[n]} for n, v in facts.items()]
    finally:
        cost_agent.load_prices, config.AI_MONTHLY_BUDGET = live_prices, budget
    numbers = pd.DataFrame(numbers)
    numbers["right"] = numbers["truth"] == numbers["agent"]
    return pd.DataFrame(rows), numbers


def share(rows):
    return f"{rows['right'].mean():.0%} ({int(rows['right'].sum())} of {len(rows)})"


def run():
    incident, incident_counts = run_incident()
    cost, cost_counts = run_cost()
    summary = table("Exact-match rate, rules only (no LLM)", ["Agent", "Numbers from its tools", "Severity"],
                    [["Incident Commander", share(incident_counts), share(incident)], ["Cost Watchdog", share(cost_counts), share(cost)]])
    cases = table("Severity, case by case", ["Agent", "Case", "Company document says", "Sentinel says", "Right?"],
                  [[agent, r.case, r.expected, r.got, "yes" if r.right else "**NO**"]
                   for agent, rows in [("Incident", incident), ("Cost", cost)] for r in rows.itertuples()])
    tables = [summary, cases]
    wrong = pd.concat([incident_counts.assign(agent_name="Incident"), cost_counts.assign(agent_name="Cost")])
    wrong = wrong[~wrong["right"]]
    if len(wrong):
        tables.append(table("Numbers that are wrong", ["Agent", "Case", "Number", "Truth", "The agent's tool says"],
                            [[r.agent_name, r.case, r.number, r.truth, r.agent] for r in wrong.itertuples()]))
    text = ["The truth is counted separately from the raw files by code that shares nothing with the agents.",
            "Only the first incident case is the untouched real log. The others are the real log plus a few added lines, or short made-up logs.",
            "This evaluation found a bug: the log reader crashed on SSH logs without any suspicious event (7 of these 13 incident cases). "
            "It was fixed before this table was made; no severity rule was changed.",
            "Costs use the saved price list (knowledge/model_prices.csv), so the result does not change when prices do."]
    data = {"incident": {"severity": incident.to_dict("records"), "numbers_right": int(incident_counts["right"].sum()),
                         "numbers": len(incident_counts)},
            "cost": {"severity": cost.to_dict("records"), "numbers_right": int(cost_counts["right"].sum()), "numbers": len(cost_counts)}}
    return section("numbers", "2. Incident and Cost agents: numbers and severities", text, tables, data), {
        "incident_cost_severity": pd.concat([incident.assign(agent="incident"), cost.assign(agent="cost")])[["agent", "case", "expected", "got", "right"]],
        "incident_cost_numbers": pd.concat([incident_counts.assign(source="incident"), cost_counts.assign(source="cost")])[
            ["source", "case", "number", "truth", "agent", "right"]]}
