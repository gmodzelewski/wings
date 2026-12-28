import json

from .catalog import GATEWAY_KEY
from .cluster import get, items, run, until


def request(ns, path="", payload=None):
    token = run("oc", "whoami", "--show-token")
    options = ["-H", "Content-Type: application/json", "-d", json.dumps(payload)] if payload else []
    response = run("oc", "exec", "-i", "-n", ns, "deploy/evalhub", "-c", "evalhub", "--",
                   "curl", "--silent", "--show-error", "--fail", "--max-time", "50",
                   "-H", "@-", "-H", "X-Tenant: " + ns, "-H", "X-User: " + run("oc", "whoami"),
                   *options, "http://127.0.0.1:8444/api/v1/evaluations/jobs" + path,
                   body=f"Authorization: Bearer {token}\n")
    return json.loads(response)


def submit(ns):
    endpoint = get("configmap", "wings-llm-endpoint", ns)["data"]
    model = dict(name=endpoint["model_name"], url=endpoint["openai_base_url"],
                 auth={"secret_ref": GATEWAY_KEY})
    task = dict(provider_id="lm_evaluation_harness", id="arc_easy",
                parameters=dict(tokenizer="gpt2", limit=2, num_examples=2))
    response = request(ns, payload=dict(name="wings-arc-easy", model=model, benchmarks=[task],
                                        experiment=dict(name="wings-evalhub")))
    return response["resource"]["id"]


def prepare(state):
    if not state.data.get("evaluation"):
        state.data["evaluation"] = submit(state.project)
        state.save()
    job = state.data["evaluation"]
    print(f"EvalHub ARC Easy {job}")

    def finished():
        status = request(state.project, "/" + job)["status"]
        phase = status["state"].lower()
        if phase in ("failed", "error", "cancelled", "canceled"):
            raise RuntimeError(f"EvalHub job {job} {phase}")
        return phase in ("completed", "succeeded", "success")

    until("EvalHub evaluation", finished, 1200, 10)


def clean(state):
    job = state.data.get("evaluation")
    if not job:
        return
    for resource in items("jobs", state.project):
        meta = resource["metadata"]
        labels = meta.get("labels", {})
        if labels.get("job_id") == job and labels.get("component") == "evaluation-job":
            run("oc", "delete", "job", meta["name"], "-n", state.project, "--timeout=180s")
    del state.data["evaluation"]
    state.save()
