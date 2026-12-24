"""python -m sentinel.eval : run every part and write EVALUATION.md and the evaluation/ folder. No LLM is called."""
from .. import config
from . import llm_quality, llm_report, methods, numbers, phishing, report, sentiment
from .freeze import changed_since_freeze


def main():
    config.LLM_PROVIDER = "offline"                          # to be sure: rules, ML model and saved answers only
    if changed := changed_since_freeze():
        print(f"WARNING: changed since the freeze: {', '.join(changed)}")
    sections, csv_files = [], {}
    for part in (methods, phishing, numbers, sentiment, llm_report, llm_quality):
        print(f"Running {part.__name__} ...", flush=True)
        section, files = part.run()
        sections.append(section)
        csv_files.update(files)
    intro = ["Sections 1-3 use no LLM: they are the results of the rules, the ML model and the word list on their own.",
             "Sections 4 and 5 use the real LLM, on small samples. The saved answers come from `python -m sentinel.eval.llm_run` and `llm_trace`.",
             "Every value has its 95% confidence interval: bootstrap (fixed seed), or Wilson where the count is 0% or 100%.",
             "The answer for every single item is in the `evaluation/` folder."]
    report.write(sections, intro, csv_files)
    print(f"Done: {report.MARKDOWN}")


if __name__ == "__main__":
    main()
