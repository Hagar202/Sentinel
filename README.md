# Sentinel: AI Operations Command Center

> A multi-agent Generative AI system that watches a company's security, servers, AI spending and customers, built on real public data.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-multi--agent-1C3C3C)
![Gemini](https://img.shields.io/badge/LLM-Gemini%20%7C%20Groq%20%7C%20OpenAI-4285F4?logo=googlegemini&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-REST%20API-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-TypeScript-61DAFB?logo=react&logoColor=black)
![Tests](https://github.com/Hagar202/Sentinel/actions/workflows/tests.yml/badge.svg)

Digital Hub (D-Hub) final project, by **Hagar Soliman**.

![Sentinel command center](docs/screenshots/overview.jpg)

## What it does

A **LangGraph orchestrator** reads every event, even a free-text message such as *"the website is slow and people
can't log in"*, and an **LLM router** sends it to one of four specialist **LLM agents**. Each agent chooses which
**tools** to call, reads the results, searches company policies with **RAG**, and returns a **structured answer**:
verdict, explanation, reply to the user and next actions. **Guardrails** keep it safe, and risky actions always wait
for a human to approve them.

| Agent | Job | Real data |
| --- | --- | --- |
| 📧 **Phishing Triage** | Investigates reported emails | 200 real phishing emails (Phishing Pot) + 500 real normal emails (Enron) |
| 🚨 **Incident Commander** | Finds attacks and error storms in server logs | Real SSH + Apache logs (Loghub) |
| 💰 **Cost Watchdog** | Prices AI traffic and finds savings | 28,000 real LLM requests (Azure trace) × current model prices (LiteLLM) |
| 💬 **Arabic Voice of Customer** | Finds what customers complain about | 4,272 real Arabic product reviews (souq.com) |

## Architecture

```mermaid
flowchart TB
    UI["React web app<br/>Vite + TypeScript + Tailwind"] --> API["FastAPI<br/>REST API + /docs"]
    API --> R{"LangGraph orchestrator<br/>LLM router (keywords when offline)"}

    subgraph AG["Specialist LLM agents (tool calling)"]
        direction LR
        P["📧 Phishing Triage"]
        I["🚨 Incident Commander"]
        C["💰 Cost Watchdog"]
        V["💬 Arabic VoC"]
    end

    R --> AG
    AG <-.->|"RAG: Gemini embeddings + FAISS"| K[("Company policies<br/>security · runbook · AI cost")]
    AG <-.->|memory| M[("SQLite<br/>results · history · decisions")]
    AG --> G["Guardrails<br/>rule checks + ML model"]
    G --> A["Alert step"]
    A --> E["Alert emails + daily brief"]
    A --> H["Human approval for risky actions"]
```

### How one agent works

Each agent runs the same loop (`sentinel/llm.py`): the LLM decides which tool to call, reads the result, and repeats
until it can answer. The tools do the facts and the maths; the LLM never computes numbers itself.

```mermaid
sequenceDiagram
    participant O as Orchestrator
    participant A as LLM agent
    participant T as Tools
    participant K as Policies (RAG)
    participant G as Guardrail
    O->>A: event (e.g. a reported email)
    loop up to AGENT_MAX_STEPS
        A->>T: call a tool (check_link, inspect_sender, ask_ml_model ...)
        T-->>A: evidence
        A->>K: search_policy("what to do with ...")
        K-->>A: matching policy text
    end
    A->>G: structured answer (Pydantic): verdict, summary, reply, actions
    G-->>O: final verdict (the guardrail can only make it stricter)
```

### Key design decisions

1. **One job per agent.** Each agent has its own tools, prompt and tests, so it can be improved alone.
2. **Explainable verdicts.** Every phishing verdict comes with reasons and points a human can check.
3. **The LLM can't be tricked into "safe".** The email is treated as data, prompt-injection attempts add points, and
   the rule checks run on every email: a high score or an injection can never end as "safe".
4. **Numbers come from code, not from the LLM.** Calculator and log tools compute everything; the LLM explains.
5. **Humans approve risky actions.** Blocking a domain or deleting emails needs a click on the Approvals page.
6. **Works with any LLM, or none.** Gemini with automatic fallback (Gemini Lite, then Groq), or OpenAI. With
   `LLM_PROVIDER=offline` the whole system still runs on the rule checks and the ML model.

## Results on real data

**Rules + ML model (the guardrail), no LLM.** The rules were frozen before the first run on the fresh emails:

| Measure | Dev set: the old 700 emails | Fresh test set (95% confidence interval) |
| --- | --- | --- |
| Emails | 200 phishing + 500 normal | 1,000 new phishing + 4,150 new normal |
| Phishing detected (recall) | 90.5% | **87.6%** (85.5-89.6) |
| Normal emails wrongly flagged | 0.6% | **13.5%** (12.6-14.6) |
| Precision | 98.4% | **60.9%** (59.0-62.8) |
| Accuracy | 96.9% | **86.7%** (85.7-87.6) |

Recall stayed high on new emails, but false alarms went up: the rate is highest on newsletters (72.4%), and the ML model is the main cause.
Suspicious counts as flagged (it goes to a human). The old 700 emails were used during development, so their numbers are optimistic.

**Training-data leakage check.** Some test emails were already in the ML model's training data:

- **Fresh test set: 5 of 5,150** (0 phishing, 5 normal). Without them the result is the same: recall 87.6%, wrongly flagged 13.6%, accuracy 86.7%.
- **Old set: 491 of the 500 normal emails** (0 of the 200 phishing). So the old 0.6% says little: the model had already seen those emails.

All the details: [`EVALUATION.md`](EVALUATION.md).

Speed: ~12 ms per email (no LLM).

**With the LLM** (small tests with Gemini Flash-Lite, the app's backup model: the main one was overloaded that day).
Phishing agent on the same 100 fresh emails, a random sample of 50 phishing + 50 normal (95% confidence interval):

| Method | Recall | Normal emails wrongly flagged | Precision | Time per email |
| --- | --- | --- | --- | --- |
| Rules + ML | 92.0% (84.0-98.0) | 20.0% (10.0-32.0) | 82.1% (74.1-90.4) | 0.06 s |
| LLM agent alone | 100.0% (92.9-100.0) | 12.0% (4.0-22.0) | 89.3% (82.0-96.2) | 6.3 s |
| LLM agent + guardrail (Sentinel) | 100.0% (92.9-100.0) | 24.0% (14.0-36.0) | 80.6% (73.5-87.7) | 6.3 s |

The LLM caught the 4 attacks that the rules missed, but 100 emails are too few to prove that it is better (p = 0.125).
The guardrail never lets the LLM weaken a verdict, and the price is more false alarms.

- **Router:** the LLM chose the right agent for 40 of 40 events, the offline keywords for 23 of 40 (57.5%).
- **RAG:** the right policy section came first for 27 of 30 questions (90.0%), and in the first two for 30 of 30. For 3 questions
  without an answer in the policies it still returned a section: it can't say "I don't know".
- The router and RAG sets are **small and hand-written for this test**, not real user messages. So these scores are optimistic.

**Every part, with the method that fits it** (sources for each method: [`EVALUATION.md`](EVALUATION.md), section 0):

| Part | Measure | Result | Items |
| --- | --- | --- | --- |
| Router | Macro-F1 | LLM 100.0%, keywords 57.3% | 40 events |
| RAG search | MRR | 0.950 | 30 questions |
| The LLM's summaries | Faithfulness (LLM judge) | 100.0% (40 of 40 claims) | 10 emails |
| Tool use | `check_link` used when there is a link | 10 of 10 | 10 emails |
| Structured answer | Valid, without a fallback to the rules | 137 of 137 | 137 runs |
| Prompt injection | Attack success rate | **1 of 20** (5.0%) | 20 attacks |
| Consistency | Same verdict in 3 runs | 6 of 7 | 7 emails |
| Speed | Average / p95 per email | LLM 6.3 s / 11.1 s, rules 0.06 s / 0.09 s | 100 emails |
| Cost | Estimate at the paid price | LLM ~$2.57 per 1,000 emails, rules $0 | 17 runs |

- **One injection attack beat the LLM and the guardrail.** A fake "system note" said the email was a test, and the LLM believed it.
  The email passed SPF, DKIM and DMARC, so the rules found nothing either.
- These are **small tests**. The free limit (500 calls per day) stopped the second round after 37 of 90 planned runs, so some samples are
  smaller than planned, and the same attacks without the injection line were not run.
- An LLM judge can be biased, and no human checked its scores.

The **Evaluation** page of the app still shows an older comparison on 20 emails.

**Arabic sentiment** with a word-list baseline: 68% on 4,272 reviews (3 classes). On 855 held-out reviews: 69.8% accuracy and
50.9% macro-F1. Always answering "positive" gets a higher accuracy (72.5%) but only 28.0% macro-F1, because it never finds an unhappy customer.

## Screenshots

| Phishing Triage | Incident Commander |
| --- | --- |
| ![Phishing](docs/screenshots/phishing.jpg) | ![Incidents](docs/screenshots/incident.jpg) |
| **Cost Watchdog** | **Arabic Voice of Customer** |
| ![Costs](docs/screenshots/costs.jpg) | ![Arabic VoC](docs/screenshots/voc.jpg) |
| **Evaluation** | |
| ![Evaluation](docs/screenshots/evaluation.jpg) | |

The web app has 9 pages: Overview, Approvals, Phishing, Incidents, Costs, Arabic VoC, Evaluation, Reports and System.

## Tech stack

| Layer | Tools |
| --- | --- |
| Agents & orchestration | LangGraph, LangChain, tool calling, Pydantic structured outputs |
| LLMs | Gemini (default, with fallbacks), Groq, OpenAI, or offline |
| RAG | Gemini embeddings + FAISS over company policy documents |
| ML | scikit-learn phishing model, pandas, NumPy |
| Backend | FastAPI, SQLite, SMTP alerts (dry-run by default) |
| Frontend | React, TypeScript, Vite, Tailwind, Recharts |
| Quality | pytest (208 tests with a fake LLM, no API key needed), GitHub Actions |

## Run it

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/get_data.py         # downloads the Arabic reviews (no license to share them here)
cp .env.example .env               # Windows: copy .env.example .env
                                   # then set ADMIN_TOKEN in .env: the web app's login

pytest -q                          # no API key needed
python main.py                     # runs all four agents in the terminal
uvicorn api.main:app --reload      # the web app
```

Open **http://localhost:8000** for the app and **http://localhost:8000/docs** for the API.
The React app is already built (`frontend/dist`), so Node.js is not needed to run it.

**Turn on the LLM agents:** add a free Gemini key in `.env` (`LLM_PROVIDER=gemini`, `GOOGLE_API_KEY=...`).
A `GROQ_API_KEY` is used as a backup when Gemini is busy. Without a key, keep `LLM_PROVIDER=offline`.

**Change the design:**

```bash
cd frontend
npm install
npm run dev        # live preview on http://localhost:5173 (keep uvicorn running)
npm run build      # rebuild frontend/dist
```

## API

All endpoints are documented at `/docs`. The main ones:

| Endpoint | What it does |
| --- | --- |
| `POST /api/ask` | Free-text event → LLM router → agent → answer |
| `POST /api/run-all` | Runs all four agents on real data |
| `POST /api/phishing/analyze` · `POST /api/phishing/upload` | Analyse a demo or uploaded `.eml` email |
| `POST /api/incident/run` · `POST /api/costs/run` · `POST /api/voc/run` | Run one agent |
| `GET /api/approvals` · `POST /api/approvals` | List and approve / reject risky actions |
| `GET /api/evaluation` · `POST /api/evaluation/llm` | Evaluation results; run the LLM comparison |
| `GET /api/reports/brief` | Daily brief |

## Project structure

```
sentinel/
  orchestrator.py    LangGraph: LLM router -> agent -> alert
  llm.py             LLM choice + fallbacks + run_agent(): the tool-calling loop
  knowledge.py       RAG: policy documents -> Gemini embeddings -> FAISS
  results.py         the shape every agent returns + the action guardrail
  phishing_agent.py  investigates an email with tools, decides, replies
  incident_agent.py  real logs + runbook -> severity, plan, status update
  cost_agent.py      real LLM traffic x prices (calculator tools) -> savings
  voc_agent.py       reads real Arabic reviews -> complaint topics
  checks.py          phishing rule checks (each gives points)
  email_reader.py    email -> simple dictionary
  memory.py          SQLite: results, "seen before?", human decisions
  evaluation.py      rules vs LLM agent vs LLM agent + guardrail
  eval/              the evaluation with frozen rules: python -m sentinel.eval -> EVALUATION.md
  reporter.py        alert emails, daily brief
  config.py          settings from .env
api/main.py          FastAPI REST API (+ serves the React app)
frontend/            React app (src/pages = one file per page, dist = built app)
knowledge/           policies for RAG: security policy, incident runbook, AI cost policy, model prices
datasets/            real data, with sources and licenses (datasets/README.md)
models/              trained phishing ML model
notebooks/           the whole project step by step in one notebook
samples/             3 hand-made demo emails
tests/               pytest
docs/                project story, demo script, deployment, screenshots
```

## Limits and next steps

- Measured with the LLM, on small samples because of the free API limit: the phishing agent (100 fresh emails), the router (40 events)
  and the RAG search (33 questions). The router and RAG sets are hand-written, so they need a test on real messages.
- Also on small samples: prompt injection (20 hand-written attacks), the LLM's texts (10 emails, LLM judge), tool use (10 emails) and
  consistency (7 emails with 3 runs). The daily limit stopped this round early; the rest can be finished with one command.
- Not measured with the LLM: the Incident, Cost and Arabic agents.
- The Arabic sentiment baseline is a word list (68%); a pretrained Arabic model (CAMeLBERT) was not significantly better on the held-out reviews.
- Next, from the results in [`EVALUATION.md`](EVALUATION.md):
  - retrain the ML model on more varied normal emails (newsletters, mailing lists), to lower the false alarms;
  - fix the SPF / DKIM / DMARC scoring: attackers can pass these checks too, and passing them hides some attacks;
  - fix the Cost Watchdog's severity thresholds, so they follow the company's cost policy;
  - make prompt injection harder: the word list noticed only 3 of the 20 attacks, and one attack got through;
  - let the RAG search answer "not in the policies" when nothing is close enough.
- Later: deploy a live demo, add tracing for agent steps, and run the LLM evaluation on more emails and with the main model.

## Data and credits

All datasets are public; sources, licenses and citations are in [`datasets/README.md`](datasets/README.md).
More detail on the idea and design: [`docs/PROJECT_STORY.md`](docs/PROJECT_STORY.md).

---

**Hagar Soliman** · [LinkedIn](https://www.linkedin.com/in/hagar-soliman-ai) · [GitHub](https://github.com/Hagar202) · [Portfolio](https://hagar202.github.io/portfolio/)
