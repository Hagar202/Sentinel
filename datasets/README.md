# Real datasets used by Sentinel

Every agent runs on **real, public data**. The three files in `samples/` are hand-made demo emails used only for the
live demo and the tests.

| Folder / file | Used by | What it is | Source | License |
| --- | --- | --- | --- | --- |
| `phishing_pot/` (200 `.eml`) | Phishing Triage | Real phishing emails with full headers, collected by honeypot mailboxes | [rf-peixoto/phishing_pot](https://github.com/rf-peixoto/phishing_pot) | CC BY-NC 4.0 |
| `enron_ham.csv` (500 rows) | Phishing evaluation | Real legitimate business emails from the Enron corpus (subject + body) | [Enron-Spam (Metsis et al., 2006)](https://github.com/MWiechmann/enron_spam_data) | GPL-3.0 (500 rows picked from their file, text unchanged) |
| `logs/OpenSSH_2k.log` | Incident Commander | 2,000 real SSH server log lines, including brute-force login attempts | [Loghub (logpai)](https://github.com/logpai/loghub) | Free for research / academic use |
| `logs/Apache_2k.log` | Incident Commander | 2,000 real Apache web server log lines with errors | [Loghub (logpai)](https://github.com/logpai/loghub) | Free for research / academic use |
| `azure_llm_trace_conv.csv` | Cost Watchdog | ~19,000 real LLM requests (chat service) from Azure production, 1 hour | [Azure LLM Inference Trace 2023](https://github.com/Azure/AzurePublicDataset/blob/master/AzureLLMInferenceDataset2023.md) | CC BY 4.0 |
| `azure_llm_trace_code.csv` | Cost Watchdog | ~8,800 real LLM requests (code service) from Azure production, 1 hour | same as above | CC BY 4.0 |
| `../knowledge/model_prices.csv` | Cost Watchdog | Real model prices per 1M tokens (refreshed live when internet is available) | [LiteLLM price list](https://github.com/BerriAI/litellm/blob/main/model_prices_and_context_window.json) | MIT |
| `arabic_product_reviews.csv` (4,272 rows) | Arabic VoC | Real Arabic customer reviews from souq.com, labelled positive / neutral / negative | [Elsahar & El-Beltagy, CICLing 2015](https://github.com/hadyelsahar/large-arabic-sentiment-analysis-resouces) | **No license given**: not in this repo, see below |
| `arabic_sentiment_lexicon.csv` | Arabic VoC | Product-domain Arabic sentiment words | same as above | **No license given**: not in this repo, see below |

## The Arabic files are downloaded, not shared here

Their authors published them for research but gave no license, so this repo may not share copies. Get them with:

```
python scripts/get_data.py
```

It downloads the same version from the authors' repository and checks the checksum. Without them, the Arabic VoC agent
and the Evaluation page say what is missing, and the tests that need them are skipped.

## Licenses

The full license texts are in [`licenses/`](licenses). The other datasets keep their own license, whatever the license
of the code. Two of them have conditions: `phishing_pot/` is for **non-commercial** use only, and the logs are for
**research or academic** use.

## Notes

- **Phishing Pot** contains real attacks. Do not open the links or attachments outside Sentinel.
  Recipient addresses belong to the dataset's honeypot mailboxes; Sentinel hides email addresses in its reports.
- **Azure trace:** prompt text is not included (privacy). Only time and token counts are real, which is exactly what
  cost needs. Which model served the traffic is not published, so Sentinel lets you pick one and compares alternatives.
- **Prices change.** `cost_agent.py` downloads the current LiteLLM price list; if there is no internet it uses the copy
  saved in `knowledge/model_prices.csv`.

## Citations

- Patel et al., "Splitwise: Efficient generative LLM inference using phase splitting", ISCA 2024.
- Zhu et al., "Loghub: A Large Collection of System Log Datasets for AI-driven Log Analytics", ISSRE 2023.
- Metsis, Androutsopoulos, Paliouras, "Spam Filtering with Naive Bayes – Which Naive Bayes?", CEAS 2006.
- ElSahar & El-Beltagy, "Building Large Arabic Multi-domain Resources for Sentiment Analysis", CICLing 2015.
