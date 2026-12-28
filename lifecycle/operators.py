import json
import re

from .cluster import get, items, objects, run, until

SUB = "subscription.operators.coreos.com"
CSV = "clusterserviceversion.operators.coreos.com"
PACKAGES = ["cluster-observability", "opentelemetry", "tempo", "loki",
            "agent-sandbox", "connectivity-link"]


def install_operators(state, packages):
    pending = []
    subscriptions = get_subscriptions()
    for package in packages:
        resources = objects(f"platform/operators/{package}-operator.yaml")
        sub = resources[-1]
        name = sub["metadata"]["name"]
        ns = sub["metadata"]["namespace"]
        found = [s for s in subscriptions if s["spec"]["name"] == name]
        if len(found) > 1:
            raise RuntimeError(f"Multiple subscriptions for {name}")
        if found:
            ns = found[0]["metadata"]["namespace"]
            name = found[0]["metadata"]["name"]
        else:
            print(f"Installing {name} in {ns}", flush=True)
            for obj in resources:
                if obj["kind"] == "OperatorGroup" and items("operatorgroup", ns):
                    continue
                state.ensure(obj, shared=obj["kind"] == "Namespace")
        pending.append((ns, name))

    for ns, name in pending:
        csv = until(f"{ns}/{name} CSV", lambda: installed(ns, name), 900)
        print(f"Ready: {csv}", flush=True)
        if csv.startswith("rhcl-operator."):
            version = re.search(r"v(\d+)\.(\d+)\.(\d+)", csv)
            if not version or tuple(map(int, version.groups())) < (1, 5, 1):
                raise RuntimeError("RHCL 1.5.1+ required; review existing subscription")


def installed(ns, name):
    sub = get(SUB, name, ns)
    status = sub.get("status", {})
    for cond in status.get("conditions", []):
        if cond["type"] == "ResolutionFailed" and cond["status"] == "True":
            raise RuntimeError(cond["message"])
    csv = status.get("installedCSV")
    if csv and (get(CSV, csv, ns) or {}).get("status", {}).get("phase") == "Succeeded":
        return csv
    return None


def get_subscriptions():
    return json.loads(run("oc", "get", SUB, "-A", "-o", "json"))["items"]
