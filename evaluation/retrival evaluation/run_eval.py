# evaluation/retrival evaluation/run_eval.py — score the agent's retrieval with DeepEval
#
# For each golden of a dataset file:
#   1. the agent runs on its input; the text it read (sections, example files, known
#      errors) is the test case's retrieval_context
#   2. a quick id check is printed (plain Python, no model): did the query analyzer decide the
#      expected kind and target, and were the expected ids read? An acceptable id read instead
#      counts as found; a lane in expect_none must read nothing; an empty list is not checked.
#   3. DeepEval scores the retrieval_context with its three retriever metrics:
#        Contextual Recall      the expected_output can be found in the text read
#        Contextual Precision   the text that helps is ranked before the text that does not
#        Contextual Relevancy   how much of the text read is about the question
# DeepEval prints the scores and saves them in results/ beside this file.
#
#   python "evaluation/retrival evaluation/run_eval.py" golden_dataset/errors.json       every golden of one file
#   python "evaluation/retrival evaluation/run_eval.py" golden_dataset/errors.json NAME  only these goldens, by name
# The dataset file must be given: one file of golden_dataset/ holds up to 72 goldens.
#
# The agent uses its own model (LLM_PROVIDER_AGENT, qwen on OpenRouter). DeepEval's judge comes from
# service/llm_service.py too, under the role "judge": LLM_PROVIDER_JUDGE and LLM_MODEL_JUDGE in .env
# (gpt-oss:120b on the Mac's Ollama: another model family than the agent, so it does not grade its own kind).

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
sys.path.insert(1, str(REPO_ROOT))
os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "1")     # DeepEval sends usage data to its servers unless told not to

from deepeval import evaluate
from deepeval.dataset import EvaluationDataset
from deepeval.evaluate import DisplayConfig
from deepeval.metrics import ContextualPrecisionMetric, ContextualRecallMetric, ContextualRelevancyMetric
from deepeval.models import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase

from agent.graph import ask
from agent.helpers import ask as ask_model
from service.llm_service import get_llm, model_for, provider_for

LANES = ["sections", "examples", "errors"]


class Judge(DeepEvalBaseLLM):
    """DeepEval's judge model, through service/llm_service.py. DeepEval takes a custom model only as a class like this."""

    def __init__(self):
        self.provider = provider_for("judge")
        super().__init__(model_for("judge"))       # sets self.name to the model, then self.model = load_model()

    def load_model(self):
        return get_llm(self.provider, model=self.name)

    def generate(self, prompt):
        return ask_model(self.model, prompt)       # the reply as text, without a <think> block

    async def a_generate(self, prompt):
        return self.generate(prompt)

    def get_model_name(self):
        return f"{self.provider} {self.name}"


def check_ids(meta, analyzer, read):
    """The quick id check: what is not as the golden expects, in words (empty: all as expected)."""
    problems = [f"{key} {analyzer[key]}, expected {meta[key]}"
                for key in ("kind", "target") if meta.get(key) and analyzer[key] != meta[key]]
    for lane in LANES:
        missed = [i for i in meta.get(f"expected_{lane}", []) if i not in read[lane]]
        acceptable_read = any(i in read[lane] for i in meta.get(f"acceptable_{lane}", []))
        if lane in meta.get("expect_none", []) and read[lane]:
            problems.append(f"{lane}: expected none, read {', '.join(read[lane])}")
        elif missed and not acceptable_read:
            problems.append(f"{lane}: missed {', '.join(missed)}")
    return problems


def run_agent(golden):
    """Run the agent on one golden: a DeepEval test case whose retrieval_context is the text it read."""
    result = ask(golden.input)
    meta = golden.additional_metadata or {}
    analyzer = next(step["output"] for step in result["steps"] if step["node"] == "query_analyzer")
    read = {"sections": [s["node_id"] for s in result["sections_read"]],
            "examples": list(dict.fromkeys(f["example"] for f in result["examples_read"])),   # one entry per file: each example once
            "errors": [e["node_id"] for e in result["errors_read"]]}
    problems = check_ids(meta, analyzer, read)
    print(f"{golden.name}: {'; '.join(problems) or 'ids as expected'}", flush=True)

    context = ([f"{s['node_id']} | {s['title']}\n{s['text']}" for s in result["sections_read"]]
               + [f"example {f['example']} | {f['file']}\n{f['text']}" for f in result["examples_read"]]
               + [f"known error {e['node_id']} | {e['title']}\n{e['text']}" for e in result["errors_read"]])
    return LLMTestCase(input=golden.input, expected_output=golden.expected_output, retrieval_context=context,
                       name=golden.name, metadata={"kind": analyzer["kind"], "target": analyzer["target"],
                                                   "read": read, "id_problems": problems})


if __name__ == "__main__":
    files = [Path(a) if Path(a).exists() else HERE / a for a in sys.argv[1:] if a.endswith(".json")]
    names = [a for a in sys.argv[1:] if not a.endswith(".json")]
    if not files:
        sys.exit('Give a dataset file, e.g. python "evaluation/retrival evaluation/run_eval.py" golden_dataset/errors.json')
    dataset = EvaluationDataset()
    dataset.add_goldens_from_json_file(str(files[0]))
    goldens = [g for g in dataset.goldens if not names or g.name in names]

    test_cases = []
    for golden in goldens:
        try:
            test_cases.append(run_agent(golden))
        except Exception as error:                 # one failed run should not end the evaluation
            print(f"{golden.name}: agent run failed: {error}")

    judge = Judge()
    print(f"\nJudge: {judge.get_model_name()}")
    evaluate(test_cases,
             metrics=[ContextualRecallMetric(model=judge), ContextualPrecisionMetric(model=judge),
                      ContextualRelevancyMetric(model=judge)],
             display_config=DisplayConfig(results_folder=str(HERE / "results")))
