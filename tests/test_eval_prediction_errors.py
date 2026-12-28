"""Evaluation adapters must propagate failures instead of scoring error text."""

import ast
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
ADAPTERS = (
    "demo/agent-tracing/evaluate_agent.py",
    "demo/agent-tracing/evaluate_agent_judges.py",
    "demo/notebooks/02_eval_improvement.ipynb",
    "demo/notebooks/03_prod_eval_judges.ipynb",
)


def prediction_adapter(relative_path, agent):
    path = ROOT / relative_path
    if path.suffix == ".ipynb":
        cells = json.loads(path.read_text())["cells"]
        source = next("".join(cell["source"]) for cell in cells
                      if "def predict_fn(" in "".join(cell.get("source", [])))
    else:
        source = path.read_text()
    function = next(node for node in ast.parse(source).body
                    if isinstance(node, ast.FunctionDef) and node.name == "predict_fn")
    namespace = {"get_agent": lambda *args: agent, "_run_version": "v2"}
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), "exec"), namespace)
    return namespace["predict_fn"]


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_prediction_failures_reach_evaluator(adapter):
    failure = RuntimeError("provider rejected request: HTTP 401 Key is blocked")
    predict = prediction_adapter(adapter, Mock(invoke=Mock(side_effect=failure)))
    with pytest.raises(RuntimeError) as caught:
        predict("What is 2+2?")
    assert caught.value is failure


@pytest.mark.parametrize("adapter", ADAPTERS)
def test_successful_prediction_returns_answer(adapter):
    agent = Mock(invoke=Mock(return_value={"messages": [SimpleNamespace(content="4")]}))
    assert prediction_adapter(adapter, agent)("What is 2+2?") == "4"
    agent.invoke.assert_called_once_with({"messages": [{"role": "user", "content": "What is 2+2?"}]})
