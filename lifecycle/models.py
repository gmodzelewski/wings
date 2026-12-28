import json

from .cluster import get, items, patch, ready, run, set_field, until, version_guard

BACKUP = ("inferenceservice", "llama-32-3b-instruct", "my-first-model")
STOP = ["metadata", "annotations", "serving.kserve.io/stop"]


def backup(action, optional=False):
    model = get(*BACKUP)
    if not model and optional:
        print("No provisioned backup model")
        return
    if not model:
        raise RuntimeError(f"Missing backup {BACKUP}")
    stopping = action == "stop"
    value = str(stopping).lower()
    if model["metadata"].get("annotations", {}).get(STOP[-1]) != value:
        patch(*BACKUP, [version_guard(model), set_field(model, STOP, value)])
    condition = "Stopped" if stopping else "Ready"
    until(f"backup model {condition}", lambda: ready(get(*BACKUP), condition), 1200)
    print(f"{BACKUP[2]}/{BACKUP[1]} {condition}")
    if stopping:
        until("free GPU", free_gpu, 240)


def free_gpu():
    key = "nvidia.com/gpu"
    free = {node["metadata"]["name"]: int(node["status"]["allocatable"].get(key, 0))
            for node in items("nodes") if ready(node) and not node["spec"].get("unschedulable")}
    for pod in json.loads(run("oc", "get", "pods", "-A", "-o", "json"))["items"]:
        name = pod["spec"].get("nodeName")
        if name in free and pod["status"]["phase"] not in ("Failed", "Succeeded"):
            for container in pod["spec"]["containers"]:
                free[name] -= int(container.get("resources", {}).get("requests", {}).get(key, 0))
    return any(count > 0 for count in free.values())


def interactive_cleanup(state):
    for kind in ("inferenceservice", "llminferenceservice"):
        for obj in items(kind, state.project):
            name = obj["metadata"]["name"]
            if input(f"Delete {kind}/{name} in {state.project}? Type its name to confirm: ") == name:
                current = get(kind, name, state.project)
                if current["metadata"]["uid"] != obj["metadata"]["uid"]:
                    raise RuntimeError(f"Replaced model {name}")
                run("oc", "delete", kind, name, "-n", state.project, "--timeout=240s")
