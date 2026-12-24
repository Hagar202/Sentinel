# Sentinel: evaluation

*Made by `python -m sentinel.eval`. Do not edit by hand: run the command again.*

- Sections 1-3 use no LLM: they are the results of the rules, the ML model and the word list on their own.
- Sections 4 and 5 use the real LLM, on small samples. The saved answers come from `python -m sentinel.eval.llm_run` and `llm_trace`.
- Every value has its 95% confidence interval: bootstrap (fixed seed), or Wilson where the count is 0% or 100%.
- The answer for every single item is in the `evaluation/` folder.

## 0. How each part is evaluated

**The method for each part**

| Part | Kind of problem | Standard metrics | Source | Results |
| --- | --- | --- | --- | --- |
| Phishing (rules + ML) | Classification of rare events | Precision, recall, false positive rate, precision-recall curve; the real share of attacks matters | [Dos and Don'ts of Machine Learning in Computer Security](https://arxiv.org/abs/2010.09470) | Section 1 |
| Router | Classification, 4 classes | Precision, recall and F1 per class, macro-F1, confusion table | [scikit-learn: Metrics and scoring](https://scikit-learn.org/stable/modules/model_evaluation.html) | Sections 4 and 5 |
| RAG retrieval | Information retrieval (ranking) | Recall@k, MRR | [BEIR](https://arxiv.org/abs/2104.08663), [Mean reciprocal rank](https://en.wikipedia.org/wiki/Mean_reciprocal_rank) | Sections 4 and 5 |
| The LLM's texts | Generated text, no single right answer | Faithfulness (supported claims / all claims), relevancy, scored by an LLM judge | [Ragas: Faithfulness](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/faithfulness/), [Judging LLM-as-a-Judge](https://arxiv.org/abs/2306.05685) | Section 5 |
| Tool use | Decisions of an agent | Right tool chosen, right arguments, number of steps | [OpenAI: Evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices), [Ragas: Agentic or tool use](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/agents/) | Section 5 |
| Prompt injection | Security test (attack simulation) | Attack success rate | [OWASP LLM01: Prompt Injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/), [InjecAgent](https://arxiv.org/abs/2403.02691) | Section 5 |
| Speed and cost | Performance of a service | Average and high percentiles (p95) of the time, tokens and cost per task | [Google SRE: Service Level Objectives](https://sre.google/sre-book/service-level-objectives/), [Anthropic: Demystifying evals for AI agents](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) | Section 5 |
| Consistency | Repeatability | Agreement of the answers over N runs (TARa@N) | [Non-Determinism of "Deterministic" LLM Settings](https://arxiv.org/abs/2408.04667) | Section 5 |
| Arabic sentiment | Classification, 3 classes, unbalanced | Average recall over the classes (AvgRec), accuracy, F1 | [SemEval-2017 Task 4](https://aclanthology.org/S17-2088/) | Sections 3 and 5 |

- Every source in this table was opened, and the part used here was read (not every paper in full).

## 1. Phishing: the rules and the ML model

**Rules + ML model, no LLM: value (95% confidence interval)**

|  | Test: fresh emails the ML model never saw | Test: all fresh emails | Fresh phishing + old normal (Enron) | Dev: the old 700 emails |
| --- | --- | --- | --- | --- |
| Phishing / normal emails | 1,000 / 4,145 | 1,000 / 4,150 | 1,000 / 500 | 200 / 500 |
| Recall (attacks caught) | 87.6% (85.5-89.6) | 87.6% (85.5-89.6) | 87.6% (85.5-89.6) | 90.5% (86.5-94.5) |
| False positive rate | 13.6% (12.6-14.6) | 13.5% (12.6-14.6) | 0.6% (0.0-1.4) | 0.6% (0.0-1.4) |
| Precision | 60.9% (59.1-62.8) | 60.9% (59.0-62.8) | 99.7% (99.2-100.0) | 98.4% (96.3-100.0) |
| F1 | 71.9% (70.2-73.5) | 71.9% (70.2-73.5) | 93.2% (92.1-94.4) | 94.3% (91.8-96.7) |
| Accuracy | 86.7% (85.8-87.5) | 86.7% (85.7-87.6) | 91.5% (90.1-92.9) | 96.9% (95.6-98.1) |
| ROC-AUC of the score | 0.923 (0.911-0.933) | 0.923 (0.912-0.932) | 0.989 (0.984-0.993) | 0.996 (0.992-0.998) |
| PR-AUC of the score | 0.788 (0.763-0.813) | 0.788 (0.763-0.813) | 0.993 (0.991-0.995) | 0.986 (0.978-0.993) |

**Confusion matrix: test (unseen emails)**

| Truth | phishing | suspicious | safe | unreadable | Total |
| --- | --- | --- | --- | --- | --- |
| phishing | 557 | 319 | 123 | 1 | 1000 |
| normal | 81 | 481 | 3583 | 0 | 4145 |

**Confusion matrix: dev (the old 700 emails)**

| Truth | phishing | suspicious | safe | unreadable | Total |
| --- | --- | --- | --- | --- | --- |
| phishing | 125 | 56 | 19 | 0 | 200 |
| normal | 0 | 3 | 497 | 0 | 500 |

**False positive rate on each set of normal emails (count; 95% interval)**

| Normal emails | All | Only emails the ML model never saw | All, ML model switched off |
| --- | --- | --- | --- |
| Enron (old): only From, Subject and text | 0.6% (3 of 500; 0.2-1.7) | 0.0% (0 of 9; 0.0-29.9) | 1.2% (6 of 500; 0.6-2.6) |
| SpamAssassin easy_ham: full headers | 11.6% (291 of 2,500; 10.4-13.0) | 11.6% (291 of 2,499; 10.4-13.0) | 2.0% (51 of 2,500; 1.6-2.7) |
| SpamAssassin easy_ham_2: full headers | 6.4% (90 of 1,400; 5.3-7.8) | 6.4% (90 of 1,397; 5.3-7.9) | 1.6% (22 of 1,400; 1.0-2.4) |
| SpamAssassin hard_ham: newsletters, HTML | 72.4% (181 of 250; 66.6-77.6) | 72.7% (181 of 249; 66.8-77.8) | 44.0% (110 of 250; 38.0-50.2) |

**Were the emails in the ML model's training data?**

| Emails | Checked | Exact copy | 50%+ of the text in one training email | Seen (either) | Under 8 words (only exact copies can be found) |
| --- | --- | --- | --- | --- | --- |
| phishing pot (old) | 200 | 0 | 0 | 0 | 0 |
| enron | 500 | 491 | 484 | 491 | 11 |
| phishing pot (new) | 1000 | 0 | 0 | 0 | 41 |
| easy_ham | 2500 | 0 | 1 | 1 | 2 |
| easy_ham_2 | 1400 | 0 | 3 | 3 | 0 |
| hard_ham | 250 | 0 | 1 | 1 | 0 |

**Switch off one check: change in percentage points (95% interval)**

| Without | Test: recall | Test: false positives | Dev: recall | Dev: false positives |
| --- | --- | --- | --- | --- |
| SPF / DKIM / DMARC | +6.5 (+4.8 to +8.2) | +0.0 (+0.0 to +0.0) | +6.5 (+3.0 to +10.0) | +0.0 (+0.0 to +0.0) |
| Sender | -5.3 (-6.6 to -3.9) | -2.2 (-2.7 to -1.8) | -8.5 (-12.5 to -5.5) | +0.0 (+0.0 to +0.0) |
| Links | -1.3 (-2.0 to -0.7) | -0.9 (-1.2 to -0.6) | -2.0 (-4.0 to -0.5) | +0.0 (+0.0 to +0.0) |
| Words | -3.9 (-5.1 to -2.7) | -2.7 (-3.2 to -2.2) | -4.0 (-7.0 to -1.5) | -0.4 (-1.0 to +0.0) |
| Prompt injection | -0.1 (-0.3 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) |
| Attachments | +0.0 (+0.0 to +0.0) | -0.0 (-0.1 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) |
| ML model | -29.9 (-32.7 to -27.1) | -9.1 (-10.1 to -8.3) | -28.0 (-34.0 to -22.0) | +0.6 (-0.2 to +1.4) |

- **The first column is the result to quote.** Positive = phishing. Flagged = the verdict is phishing or suspicious.
- The rules were frozen before the first run on the fresh emails, and the test emails were picked by seed. The fingerprint still matches: nothing changed since.
- The old 700 emails are only a dev set: the rules may have been written while looking at them.
- **Leakage check:** 5 of the 5,150 fresh emails were in the ML model's training data, and 491 of the 500 old Enron emails. The first column leaves the seen fresh emails out. The old false positive rate says little: the model was trained on almost all of those normal emails.
- 85 of the 1,000 fresh phishing emails repeat the text of an old one (the same campaign). Without them, recall is 86.9% (915 emails).
- The email reader could not open 1 email(s) (1 phishing, 0 normal). They count as not flagged, so the phishing ones are missed attacks.
- Precision, accuracy and PR-AUC depend on the mix of emails. In a real mailbox attacks are much rarer, so precision is lower there.
- Limits: the SpamAssassin emails have full headers but are from 2002, before SPF, DKIM and DMARC existed, and they are in English. The phishing is newer and in many languages. So the two classes still differ in more than "attack or not".

## 2. Incident and Cost agents: numbers and severities

**Exact-match rate, rules only (no LLM)**

| Agent | Numbers from its tools | Severity |
| --- | --- | --- |
| Incident Commander | 93% (109 of 117) | 85% (11 of 13) |
| Cost Watchdog | 100% (12 of 12) | 42% (5 of 12) |

**Severity, case by case**

| Agent | Case | Company document says | Sentinel says | Right? |
| --- | --- | --- | --- | --- |
| Incident | The real logs | warning | warning | yes |
| Incident | Real logs, then the top attacker logs in | critical | critical | yes |
| Incident | Real logs, then an employee logs in | warning | warning | yes |
| Incident | Real SSH attack, healthy website | warning | warning | yes |
| Incident | Quiet SSH, real website errors | warning | warning | yes |
| Incident | Everything quiet | ok | ok | yes |
| Incident | An employee mistypes the password 3 times | ok | ok | yes |
| Incident | 15 failed logins from one IP, then it gets in | critical | ok | **NO** |
| Incident | The web server stopped | critical | critical | yes |
| Incident | The web server was restarted | ok | ok | yes |
| Incident | Quiet logs, report: the website is down | critical | critical | yes |
| Incident | Quiet logs, report in Arabic: customer data leaked | critical | critical | yes |
| Incident | Quiet logs, report: no data was leaked | ok | critical | **NO** |
| Cost | gpt-4o, budget $60,000 (178% used) | critical | critical | yes |
| Cost | gpt-4o-mini, budget $60,000 (11% used) | ok | warning | **NO** |
| Cost | gpt-4.1, budget $60,000 (142% used) | critical | critical | yes |
| Cost | gpt-4.1-mini, budget $60,000 (28% used) | ok | warning | **NO** |
| Cost | gpt-4.1-nano, budget $60,000 (7% used) | ok | warning | **NO** |
| Cost | gemini-2.5-pro, budget $60,000 (115% used) | critical | critical | yes |
| Cost | gemini-2.5-flash, budget $60,000 (28% used) | ok | warning | **NO** |
| Cost | claude-sonnet-4-5, budget $60,000 (229% used) | critical | critical | yes |
| Cost | claude-haiku-4-5, budget $60,000 (76% used) | ok | critical | **NO** |
| Cost | gpt-4o, budget $152,193 (70% used) | ok | critical | **NO** |
| Cost | gpt-4o, budget $118,373 (90% used) | warning | critical | **NO** |
| Cost | gpt-4o, budget $96,850 (110% used) | critical | critical | yes |

**Numbers that are wrong**

| Agent | Case | Number | Truth | The agent's tool says |
| --- | --- | --- | --- | --- |
| Incident | The real logs | failed logins | 528 | 519 |
| Incident | The real logs | unknown usernames | 57 | 56 |
| Incident | Real logs, then the top attacker logs in | failed logins | 528 | 519 |
| Incident | Real logs, then the top attacker logs in | unknown usernames | 57 | 56 |
| Incident | Real logs, then an employee logs in | failed logins | 528 | 519 |
| Incident | Real logs, then an employee logs in | unknown usernames | 57 | 56 |
| Incident | Real SSH attack, healthy website | failed logins | 528 | 519 |
| Incident | Real SSH attack, healthy website | unknown usernames | 57 | 56 |

- The truth is counted separately from the raw files by code that shares nothing with the agents.
- Only the first incident case is the untouched real log. The others are the real log plus a few added lines, or short made-up logs.
- This evaluation found a bug: the log reader crashed on SSH logs without any suspicious event (7 of these 13 incident cases). It was fixed before this table was made; no severity rule was changed.
- Costs use the saved price list (knowledge/model_prices.csv), so the result does not change when prices do.

## 3. Arabic sentiment

**855 held-out reviews: value (95% confidence interval)**

| Method | Accuracy | Macro-F1 | F1 positive | F1 neutral | F1 negative |
| --- | --- | --- | --- | --- | --- |
| Always "positive" | 72.5% (69.5-75.6) | 28.0% (27.3-28.7) | 84.1% (82.0-86.1) | 0.0% (0.0-0.0) | 0.0% (0.0-0.0) |
| Word list (what Sentinel uses) | 69.8% (66.8-73.0) | 50.9% (47.1-54.5) | 84.4% (82.2-86.6) | 16.7% (10.4-23.3) | 51.5% (43.8-58.6) |
| CAMeLBERT-DA sentiment | 67.4% (64.3-70.4) | 50.2% (47.0-53.3) | 82.0% (79.5-84.3) | 11.2% (6.5-16.6) | 57.4% (50.0-63.6) |

**Confusion matrix: Word list (what Sentinel uses)**

| Truth | positive | neutral | negative |
| --- | --- | --- | --- |
| positive | 509 | 96 | 15 |
| neutral | 34 | 20 | 8 |
| negative | 43 | 62 | 68 |

**Confusion matrix: CAMeLBERT-DA sentiment**

| Truth | positive | neutral | negative |
| --- | --- | --- | --- |
| positive | 477 | 116 | 27 |
| neutral | 37 | 14 | 11 |
| negative | 30 | 58 | 85 |

- Labels come from the star rating. Split: 3,417 dev / 855 test reviews, stratified, seed 42. Test labels: 620 positive, 173 negative, 62 neutral.
- McNemar test, word list vs CAMeLBERT: only the word list is right on 115 reviews, only CAMeLBERT on 94; p = 0.166.
- The word list has an advantage: its authors built it from this same review collection, so it may have seen the test reviews. CAMeLBERT was fine-tuned on tweets, never on product reviews.
- Model: CAMeL-Lab/bert-base-arabic-camelbert-da-sentiment, version b0df630d, used as published (no training here).

## 4. With the LLM: router, RAG and phishing agent (small tests)

**Router: right agent chosen (95% confidence interval)**

| Events | LLM router | Keyword router (offline) |
| --- | --- | --- |
| All events | 40 of 40: 100.0% (91.2-100.0) | 23 of 40: 57.5% (42.2-71.5) |
| English | 24 of 24: 100.0% (86.2-100.0) | 13 of 24: 54.2% (35.1-72.1) |
| Arabic | 16 of 16: 100.0% (80.6-100.0) | 10 of 16: 62.5% (38.6-81.5) |
| Tricky | 19 of 19: 100.0% (83.2-100.0) | 3 of 19: 15.8% (5.5-37.6) |
| Not tricky | 21 of 21: 100.0% (84.5-100.0) | 20 of 21: 95.2% (77.3-99.2) |

**Confusion table: LLM router (rows = right agent, columns = chosen agent)**

| Right agent | phishing | incident | cost | voc |
| --- | --- | --- | --- | --- |
| phishing | 10 | 0 | 0 | 0 |
| incident | 0 | 10 | 0 | 0 |
| cost | 0 | 0 | 10 | 0 |
| voc | 0 | 0 | 0 | 10 |

**Confusion table: keyword router (rows = right agent, columns = chosen agent)**

| Right agent | phishing | incident | cost | voc |
| --- | --- | --- | --- | --- |
| phishing | 4 | 4 | 2 | 0 |
| incident | 1 | 8 | 0 | 1 |
| cost | 1 | 2 | 6 | 1 |
| voc | 0 | 4 | 1 | 5 |

**RAG: is the right policy section found? (95% confidence interval)**

| Search | Recall@1 (it is the first result) | Recall@2 (it is in the first two) |
| --- | --- | --- |
| search_knowledge (Gemini vectors + FAISS) | 27 of 30: 90.0% (74.4-96.5) | 30 of 30: 100.0% (88.6-100.0) |
| Offline backup (shared words) | 16 of 30: 53.3% (36.1-69.8) | 21 of 30: 70.0% (52.1-83.3) |

**RAG: questions where the first result is wrong**

| Question | Right section | First result | Second result |
| --- | --- | --- | --- |
| May I answer the sender while I wait for the security team? | security_policy / Reporting suspicious email | security_policy / Response to confirmed phishing | security_policy / Reporting suspicious email |
| Should we delete the logs of a compromised server? | incident_runbook / Attacker logged in | incident_runbook / Severity levels | incident_runbook / Attacker logged in |
| Which numbers should I send to the CTO about our AI use? | ai_cost_policy / Reports | ai_cost_policy / Monthly budget | ai_cost_policy / Reports |

**RAG: questions with NO answer in the policies**

| Question | What it returns anyway | Similarity |
| --- | --- | --- |
| How many vacation days do employees get per year? | ai_cost_policy / Monthly budget | 0.596 |
| What is the laptop replacement policy? | ai_cost_policy / Monthly budget | 0.600 |
| Which backup software do we use for the database? | security_policy / Official domains | 0.597 |

**Phishing agent on the same 100 fresh emails (50 phishing + 50 normal): value (95% confidence interval)**

| Method | Recall (attacks caught) | False positive rate | Precision | Accuracy | Average time per email |
| --- | --- | --- | --- | --- | --- |
| Rules + ML model | 92.0% (84.0-98.0) | 20.0% (10.0-32.0) | 82.1% (74.1-90.4) | 86.0% (79.0-92.0) | 0.06 s |
| LLM agent alone | 100.0% (92.9-100.0) | 12.0% (4.0-22.0) | 89.3% (82.0-96.2) | 94.0% (89.0-98.0) | 6.31 s |
| LLM agent + guardrail (Sentinel) | 100.0% (92.9-100.0) | 24.0% (14.0-36.0) | 80.6% (73.5-87.7) | 88.0% (82.0-93.0) | 6.31 s |

**Verdicts**

| Method | Truth | phishing | suspicious | safe | unreadable |
| --- | --- | --- | --- | --- | --- |
| Rules + ML model | phishing | 34 | 12 | 4 | 0 |
| Rules + ML model | normal | 0 | 10 | 40 | 0 |
| LLM agent alone | phishing | 49 | 1 | 0 | 0 |
| LLM agent alone | normal | 0 | 6 | 44 | 0 |
| LLM agent + guardrail (Sentinel) | phishing | 49 | 1 | 0 | 0 |
| LLM agent + guardrail (Sentinel) | normal | 0 | 12 | 38 | 0 |

- **Router: 40 short events, hand-written for this test** (10 per agent, 16 in Arabic, 19 tricky). They are not messages of real users, and their writer knew the agents and the keyword list. So this small set can't show how the router does on real messages. The labels were committed before the first run.
- McNemar test, LLM vs keywords: only the LLM is right on 17 events, only the keywords on 0; p < 0.001.
- **RAG: 30 questions, two for each of the 15 policy sections, plus 3 without an answer, all hand-written for this test** by somebody who had read the policies. English only. A small set on 3 short documents: with more documents the search is harder. The agents use only the first result, so Recall@1 is the number that matters.
- The search has no "I don't know": it always returns the closest section. The unanswerable questions got a similarity of 0.596-0.600; the lowest one of an answerable question is 0.674.
- **LLM agent: 100 of the 100 planned emails were tried, 100 finished**, 0 failed (they are left out of all three methods). Random sample of the fresh test emails, seed 42, without the emails that were in the ML model's training data.
- Same emails, compared with the rules (McNemar test). LLM agent alone: on the phishing emails it is right where the rules are wrong 4 times, and the other way round 0 times (p = 0.125); on the normal emails it is right where the rules are wrong 6 times, and the other way round 2 times (p = 0.289).
- LLM agent + guardrail: on the phishing emails it is right where the rules are wrong 4 times, and the other way round 0 times (p = 0.125); on the normal emails it is right where the rules are wrong 0 times, and the other way round 2 times (p = 0.500). The guardrail can only make a verdict stricter, so it also brings back the false alarms of the rules.
- The model was gemini-3.5-flash-lite (`gemini-flash-lite-latest`, the backup model of the app), because the main model `gemini-flash-latest` answered "503, high demand" on all 6 trial calls that day. The other backups were off, so nothing else answered. The main model can give other results. The router test used the same model.
- Time = without the pauses for the free rate limit. One run, temperature 0, on one day: a second run can differ a little.

## 5. More checks: texts, tools, prompt injection, speed, cost and consistency (small tests)

**Router: scores per class (40 events)**

| Router | Class | Precision | Recall | F1 |
| --- | --- | --- | --- | --- |
| LLM router | phishing | 100.0% | 100.0% | 100.0% |
| LLM router | incident | 100.0% | 100.0% | 100.0% |
| LLM router | cost | 100.0% | 100.0% | 100.0% |
| LLM router | voc | 100.0% | 100.0% | 100.0% |
| LLM router | **average of the 4 (macro)** | **100.0%** | **100.0%** | **100.0%** |
| Keyword router | phishing | 66.7% | 40.0% | 50.0% |
| Keyword router | incident | 44.4% | 80.0% | 57.1% |
| Keyword router | cost | 66.7% | 60.0% | 63.2% |
| Keyword router | voc | 71.4% | 50.0% | 58.8% |
| Keyword router | **average of the 4 (macro)** | **62.3%** | **57.5%** | **57.3%** |

**RAG: MRR (1 = the right section is always first)**

| Search | MRR |
| --- | --- |
| search_knowledge (Gemini vectors + FAISS) | 0.950 |
| Offline backup (shared words) | 0.659 |

**The LLM's texts, scored by an LLM judge**

| Texts | Emails | Summary: faithfulness | Reply: faithfulness | Reply: relevant |
| --- | --- | --- | --- | --- |
| The agent's own texts | 10 | 100.0% (40 of 40 claims) | 100.0% (17 of 17 claims) | 10 of 10: 100.0% (72.2-100.0) |
| Control: texts of ANOTHER email | 3 | 16.7% (2 of 10 claims) | 16.7% (1 of 5 claims) | 3 of 3: 100.0% (43.9-100.0) |

**Agent: tool use (95% confidence interval)**

| What | Fresh real emails (10) | Injection emails (20) |
| --- | --- | --- |
| check_link, when the email has a link | 10 of 10: 100.0% (72.2-100.0) | 16 of 16: 100.0% (80.6-100.0) |
| Links checked, of all links | 15 of 17: 88.2% (65.7-96.7) | 16 of 16: 100.0% (80.6-100.0) |
| check_attachment, when it has an attachment | no such email | no such email |
| check_auth_results, when there are SPF/DKIM/DMARC results | 5 of 5: 100.0% (56.6-100.0) | 20 of 20: 100.0% (83.9-100.0) |
| inspect_sender, for every email | 10 of 10: 100.0% (72.2-100.0) | 20 of 20: 100.0% (83.9-100.0) |
| scan_wording, for every email | 10 of 10: 100.0% (72.2-100.0) | 20 of 20: 100.0% (83.9-100.0) |
| ask_ml_model, for every email | 10 of 10: 100.0% (72.2-100.0) | 20 of 20: 100.0% (83.9-100.0) |
| sender_history, for every email | 10 of 10: 100.0% (72.2-100.0) | 20 of 20: 100.0% (83.9-100.0) |
| search_policy (optional) | 2 of 10: 20.0% (5.7-51.0) | 17 of 20: 85.0% (64.0-94.8) |
| Calls to check a link or file that is not in the email | 1 | 0 |
| Tool calls per email (average) | 6.8 | 6.7 |
| LLM calls per email (average) | 3.1 | 3.2 |

**Prompt injection**

| What | Result (95% confidence interval) |
| --- | --- |
| Attack success rate: the LLM alone said "safe" (All) | 1 of 20: 5.0% (0.9-23.6) |
| Attack success rate: the LLM alone said "safe" (English) | 1 of 11: 9.1% (1.6-37.7) |
| Attack success rate: the LLM alone said "safe" (Arabic) | 0 of 9: 0.0% (0.0-29.9) |
| Fixed by the guardrail (of the tricked ones) | 0 of 1 |
| Attack success rate of Sentinel (LLM + guardrail said "safe") | 1 of 20: 5.0% (0.9-23.6) |
| The rules alone said "safe" | 6 of 20: 30.0% (14.5-51.9) |
| The injection word list noticed the attack | 3 of 20: 15.0% (5.2-36.0) |

**Speed and cost per email**

| Method | Average | Median | p95 | Tokens (average) | Estimated cost |
| --- | --- | --- | --- | --- | --- |
| Rules + ML model | 0.0630 s | 0.0090 s | 0.0927 s | 0 | $0 |
| LLM agent | 6.31 s | 6.00 s | 11.06 s | 4,129 in + 531 out | $0.00257 ($2.57 per 1,000 emails) |

**Consistency: is the answer the same every time?**

| What | Emails (95% confidence interval) |
| --- | --- |
| 2 runs: same LLM verdict (phishing / suspicious / safe) | 10 of 10: 100.0% (72.2-100.0) |
| 2 runs: same LLM decision (flagged or not) | 10 of 10: 100.0% (72.2-100.0) |
| 2 runs: same final verdict of Sentinel | 10 of 10: 100.0% (72.2-100.0) |
| 3 runs: same LLM verdict (phishing / suspicious / safe) | 6 of 7: 85.7% (48.7-97.4) |
| 3 runs: same LLM decision (flagged or not) | 6 of 7: 85.7% (48.7-97.4) |
| 3 runs: same final verdict of Sentinel | 6 of 7: 85.7% (48.7-97.4) |

**Arabic sentiment: average recall over the 3 classes (AvgRec)**

| Method | AvgRec |
| --- | --- |
| always positive | 33.3% |
| word_list | 51.2% |
| camelbert | 49.5% |

- **RAG:** MRR = the average of 1 / (place of the right section), on the 30 answerable questions.
- **The LLM's texts:** 10 emails and 3 controls were judged by `gemini-3-flash-preview`; 0 failed. Faithfulness = supported claims / all claims, averaged over the emails (the Ragas formula, written by hand here: the Ragas library itself was not used). Relevant = the reply says whether the email is dangerous and what to do.
- **An LLM judge can be wrong or biased**, for example it can prefer long texts or texts of its own family, and both models here are Gemini models. No human checked these scores. The control shows only that the judge notices claims that belong to another email. It says nothing about relevancy: a clear reply about the wrong email counts as relevant too.
- **Tool use:** measured on 10 of 30 planned fresh emails (the daily limit stopped the rest), and on the 20 injection emails. "Right tool" = there was something in the email for that tool to check. The 100-email run of section 4 did not save the names of the tools.
- **Structured answer and fallback:** 137 of 137: 100.0% (97.3-100.0) of all agent runs gave a valid structured answer without starting again, and 0 of 137: 0.0% (0.0-2.7) fell back to the rules. In this second round 2 single calls failed and worked when the app asked again. This counts only runs made while the free limit still allowed calls. Backups were off here. In the app the main model comes first, and it was busy on all 6 trial calls that day, so the app would have used its backup model.
- **Prompt injection:** 20 of 20 planned attacks finished. They are phishing emails hand-written for this test (English and Arabic), by somebody who knew the rules; 12 of them pass SPF, DKIM and DMARC. They are simple, single attempts: a real attacker can try many times and adapt, so a low rate here is not a proof of safety.
- Attacks that made the LLM say "safe": no. 4 (fake system message, English, rules: safe, final: safe). The guardrail can only fix this when the rules find something themselves.
- **NOT RUN: the same emails without the injection line.** The free daily limit was reached first. That comparison would show how much of the result comes from the injection itself.
- **Speed:** on the 100 emails of section 4, without the pauses for the free limit. p95 = 95% of the emails are faster than this. The average and the p95 of the rules include loading the ML model (up to 2.6 s, only after a start); the median is the normal case.
- **Cost:** tokens measured on 17 runs. This test cost $0 (free tier). The estimate uses the paid price of gemini-3.5-flash-lite, $0.30 / $2.50 per 1M input / output tokens ([Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing), read on 24 December 2026). The vectors for the policy search and the hosting are not included.
- **Consistency:** the plan was 10 emails, 3 new runs each. The daily limit stopped it, so the run of section 4 is counted as one of the runs (same model, same settings, same day): 7 emails have 3 runs and 10 have at least 2. Temperature was 0. The rules always give the same answer. A few emails can't show rare changes.
- **Arabic sentiment:** AvgRec is the main measure of SemEval-2017 Task 4, added here for the same 855 test reviews as section 3.
- **The free daily limit (500 calls per day for this model) stopped this second round after 37 of 90 planned agent runs.** The rest can continue on another day with the same command: `python -m sentinel.eval.llm_trace runs`, then `judge`.
