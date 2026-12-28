import json
import subprocess
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SYSTEM = "wings-system"
APPS = "redhat-ods-applications"
MONITORING = "redhat-ods-monitoring"
INFRA = "redhat-ai-gateway-infra"
KUADRANT = "kuadrant-system"
INGRESS = "openshift-ingress"
TENANT = "models-as-a-service"


def run(*args, body=None, sensitive=False, timeout=600):
    result = subprocess.run(args, input=body, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        message = "sensitive operation failed" if sensitive else result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"{' '.join(args[:3])}: {message}")
    return result.stdout.strip()


def namespace(ns):
    return ["-n", ns] if ns else []


def get(resource, name="", ns=None):
    target = [name, "--ignore-not-found"] if name else []
    output = run("oc", "get", resource, *target, *namespace(ns), "-o", "json", "--request-timeout=25s")
    return json.loads(output) if output else None


def items(resource, ns=None):
    return get(resource, ns=ns)["items"]


def ready(obj, kind="Ready"):
    return any(c["type"] == kind and c["status"] == "True"
               for c in (obj or {}).get("status", {}).get("conditions", []))


def until(description, check, timeout=600, interval=5):
    deadline = time.monotonic() + timeout
    result = check()
    if not result:
        print(f"Waiting for {description}", flush=True)
    while not result:
        if time.monotonic() >= deadline:
            raise RuntimeError(f"Timeout waiting for {description}")
        time.sleep(interval)
        result = check()
    return result


def rollout(name, ns, timeout=600):
    until(f"{ns}/{name}", lambda: get("deployment", name, ns), timeout)
    run("oc", "rollout", "status", f"deployment/{name}", "-n", ns,
        f"--timeout={timeout}s", timeout=timeout + 10)


def objects(filename):
    return [doc for doc in yaml.safe_load_all((ROOT / filename).read_text()) if doc]


def create(obj):
    return json.loads(run("oc", "create", "-f", "-", "-o", "json", body=json.dumps(obj),
                          sensitive=obj["kind"] == "Secret"))


def resource_type(obj):
    group = obj["apiVersion"].split("/")[0]
    suffix = "" if group == "v1" else "." + group
    return obj["kind"].lower() + suffix


def identity(obj):
    meta = obj["metadata"]
    return resource_type(obj), meta["name"], meta.get("namespace")


def document(kind, name, ns=None, **fields):
    metadata = {"name": name}
    if ns:
        metadata["namespace"] = ns
    return {"apiVersion": "v1", "kind": kind, "metadata": metadata, **fields}


def patch(resource, name, ns, changes):
    run("oc", "patch", resource, name, *namespace(ns), "--type=json", "-p", json.dumps(changes))


def pointer(path):
    return "/" + "/".join(key.replace("~", "~0").replace("/", "~1") for key in path)


def lookup(obj, path):
    for field in path:
        if not isinstance(obj, dict) or field not in obj:
            return {}
        obj = obj[field]
    return {"value": obj}


def set_field(obj, path, value):
    missing = next((i for i in range(1, len(path)) if not lookup(obj, path[:i])), len(path))
    for key in reversed(path[missing:]):
        value = {key: value}
    return {"op": "add", "path": pointer(path[:missing]), "value": value}


def version_guard(obj):
    return {"op": "test", "path": "/metadata/resourceVersion",
            "value": obj["metadata"]["resourceVersion"]}
