import json
import os
import sys
import time
from pathlib import Path

import mlflow
import requests


def check_agents():
    experiment = mlflow.get_experiment_by_name("wings-react-agent")
    if not experiment:
        raise RuntimeError("Missing agent experiment")
    started = int(time.time() * 1000)
    for service in ("langgraph-react-agent", "wings-react-agent-sbx"):
        payload = dict(model=os.environ["MAAS_MODEL"], messages=[
            dict(role="user", content="Use your calculator to compute 25 times 17.")])
        response = requests.post(f"http://{service}:8080/v1/chat/completions", json=payload, timeout=100)
        response.raise_for_status()
        if "425" not in response.json()["choices"][0]["message"]["content"]:
            raise RuntimeError(f"Incorrect calculation from {service}")
        print(f"PASS {service} calculator")
    for attempt in range(12):
        traces = mlflow.search_traces(experiment_ids=[experiment.experiment_id],
                                     max_results=6, return_type="list")
        current = [t for t in traces if t.info.request_time >= started and t.data.spans
                   and str(t.info.state).split(".")[-1] == "OK"]
        if len(current) >= 2:
            print("PASS persisted traces", *[t.info.trace_id for t in current])
            return
        time.sleep(3)
    raise RuntimeError("Missing successful MLflow traces")


def verify(project, features):
    if os.environ["MLFLOW_WORKSPACE"] != project:
        raise RuntimeError("Wrong MLflow workspace")
    sys.path.insert(0, "demo/agent-tracing")
    import traced_agent
    if not Path("demo/notebooks/01_agent_tracing_autolog.ipynb").is_file():
        raise RuntimeError("Missing notebook")
    print("PASS notebook imports and workspace")
    if features["playground"]:
        response = requests.get("http://wings-ogx-service:8321/v1/models", timeout=20)
        response.raise_for_status()
        if not any(model["id"].endswith("/" + os.environ["MAAS_MODEL"]) for model in response.json()["data"]):
            raise RuntimeError("OGX model not registered")
        print("PASS OGX model registration")
    if features["agent"]:
        check_agents()


if __name__ == "__main__":
    verify(sys.argv[1], json.loads(sys.argv[2]))
