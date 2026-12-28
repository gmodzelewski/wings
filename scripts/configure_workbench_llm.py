"""Configure dashboard-supported Secret references and wait for the updated pod."""

import argparse
import base64
import hashlib
import json
import subprocess
import time

SECRET_NAME = "wings-judge-llm"
SECRET_KEYS = (
    "JUDGE_API_KEY", "JUDGE_BASE_URL", "JUDGE_MODEL",
    "MAAS_API_KEY", "MAAS_BASE_URL", "MAAS_MODEL",
)
REVISION_ENV = "WINGS_LLM_CONFIG_REVISION"


def has_secret_references(notebook, workbench):
    containers = notebook["spec"]["template"]["spec"]["containers"]
    container = next(item for item in containers if item["name"] == workbench)
    entries = {item["name"]: item for item in container.get("env", [])}
    references = [entries.get(key, {}).get("valueFrom", {}).get("secretKeyRef", {}) for key in SECRET_KEYS]
    return all(reference.get("name") == SECRET_NAME and reference.get("key") == key
               and not reference.get("optional", False)
               for key, reference in zip(SECRET_KEYS, references))


def secret_revision(secret):
    values = {key: base64.b64decode(secret["data"][key]).decode() for key in SECRET_KEYS}
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def configuration_patch(notebook, workbench, revision):
    template = notebook["spec"]["template"]
    index = next(index for index, container in enumerate(template["spec"]["containers"])
                 if container["name"] == workbench)
    existing = template["spec"]["containers"][index].get("env", [])
    current_revision = next((item.get("value") for item in existing if item["name"] == REVISION_ENV), None)
    if has_secret_references(notebook, workbench) and current_revision == revision:
        return []
    environment = [entry for entry in template["spec"]["containers"][index].get("env", [])
                   if entry["name"] not in (*SECRET_KEYS, REVISION_ENV)]
    environment.extend({"name": key, "valueFrom": {"secretKeyRef": {"name": SECRET_NAME, "key": key}}}
                       for key in SECRET_KEYS)
    environment.append({"name": REVISION_ENV, "value": revision})
    return [
        {"op": "test", "path": "/metadata/resourceVersion", "value": notebook["metadata"]["resourceVersion"]},
        {"op": "add", "path": f"/spec/template/spec/containers/{index}/env", "value": environment},
    ]


def pod_matches_revision(pod, workbench, revision):
    statuses = pod.get("status", {}).get("containerStatuses", [])
    container = next((item for item in pod["spec"]["containers"] if item["name"] == workbench), None)
    if container is None:
        return False
    current_revision = next((item.get("value") for item in container.get("env", [])
                             if item["name"] == REVISION_ENV), None)
    return (
        current_revision == revision
        and pod.get("status", {}).get("phase") == "Running"
        and bool(statuses) and all(status["ready"] for status in statuses)
    )


def oc(arguments, body=None):
    result = subprocess.run(["oc", "--request-timeout=20s", *arguments],
                            input=body, text=True, capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(f"oc {arguments[0]} failed (exit {result.returncode})")
    return result.stdout


def configure(project, workbench, timeout):
    notebook = json.loads(oc(["get", "notebook", workbench, "-n", project, "-o", "json"]))
    secret = json.loads(oc(["get", "secret", SECRET_NAME, "-n", project, "-o", "json"]))
    revision = secret_revision(secret)
    patch = configuration_patch(notebook, workbench, revision)
    if patch:
        oc(["patch", "notebook", workbench, "-n", project, "--type=json", "--patch-file=/dev/stdin"],
           json.dumps(patch))
        print("Workbench Secret references configured; waiting for updated pod", flush=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        pods = json.loads(oc(["get", "pods", "-n", project, "-o", "json"]))["items"]
        if any(pod_matches_revision(pod, workbench, revision) for pod in pods):
            print("Workbench Ready with current LLM Secret configuration", flush=True)
            return
        time.sleep(3)
    raise RuntimeError(f"Workbench {workbench} did not become Ready with the updated Secret references")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="my-first-model")
    parser.add_argument("--workbench", default="wings-demo")
    parser.add_argument("--timeout", type=int, default=300)
    arguments = parser.parse_args()
    configure(arguments.project, arguments.workbench, arguments.timeout)
