"""How every part of Sentinel is evaluated, and who says so. Every source was opened, and the part used here was read."""
from .report import section, table

ROWS = [
    ("Phishing (rules + ML)", "Classification of rare events", "Precision, recall, false positive rate, precision-recall curve; the real share of attacks matters",
     "[Dos and Don'ts of Machine Learning in Computer Security](https://arxiv.org/abs/2010.09470)", "Section 1"),
    ("Router", "Classification, 4 classes", "Precision, recall and F1 per class, macro-F1, confusion table",
     "[scikit-learn: Metrics and scoring](https://scikit-learn.org/stable/modules/model_evaluation.html)", "Sections 4 and 5"),
    ("RAG retrieval", "Information retrieval (ranking)", "Recall@k, MRR",
     "[BEIR](https://arxiv.org/abs/2104.08663), [Mean reciprocal rank](https://en.wikipedia.org/wiki/Mean_reciprocal_rank)", "Sections 4 and 5"),
    ("The LLM's texts", "Generated text, no single right answer", "Faithfulness (supported claims / all claims), relevancy, scored by an LLM judge",
     "[Ragas: Faithfulness](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/faithfulness/), "
     "[Judging LLM-as-a-Judge](https://arxiv.org/abs/2306.05685)", "Section 5"),
    ("Tool use", "Decisions of an agent", "Right tool chosen, right arguments, number of steps",
     "[OpenAI: Evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices), "
     "[Ragas: Agentic or tool use](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/agents/)", "Section 5"),
    ("Prompt injection", "Security test (attack simulation)", "Attack success rate",
     "[OWASP LLM01: Prompt Injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/), [InjecAgent](https://arxiv.org/abs/2403.02691)", "Section 5"),
    ("Speed and cost", "Performance of a service", "Average and high percentiles (p95) of the time, tokens and cost per task",
     "[Google SRE: Service Level Objectives](https://sre.google/sre-book/service-level-objectives/), "
     "[Anthropic: Demystifying evals for AI agents](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)", "Section 5"),
    ("Consistency", "Repeatability", "Agreement of the answers over N runs (TARa@N)",
     "[Non-Determinism of \"Deterministic\" LLM Settings](https://arxiv.org/abs/2408.04667)", "Section 5"),
    ("Arabic sentiment", "Classification, 3 classes, unbalanced", "Average recall over the classes (AvgRec), accuracy, F1",
     "[SemEval-2017 Task 4](https://aclanthology.org/S17-2088/)", "Sections 3 and 5"),
]


def run():
    return section("methods", "0. How each part is evaluated", ["Every source in this table was opened, and the part used here was read (not every paper in full)."],
                   [table("The method for each part", ["Part", "Kind of problem", "Standard metrics", "Source", "Results"], ROWS)], {}), {}
