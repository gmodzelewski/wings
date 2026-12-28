import os
import re

from .cluster import ROOT, objects

CATALOG = objects("charts/wings-catalog/values.yaml")[0]
UPSTREAM = "wings-maas-upstream-api-key"
SKIP = dict(agent="AGENT", playground="OGX", evalhub="EVALHUB", maas="MAAS",
            monitoring="OBSERVABILITY", mcp="MCP")


def load(name):
    config = objects(f"profiles/{name}.yaml")[0]
    features = config["features"]
    if set(features) != set(SKIP) or not all(isinstance(v, bool) for v in features.values()):
        raise ValueError(f"Invalid feature selection in {name}")
    config["project"] = os.environ.get("WINGS_PROJECT", config["project"])
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,60}[a-z0-9]", config["project"]):
        raise ValueError("Invalid WINGS_PROJECT")
    if config["project"].startswith(("openshift-", "kube-")) or config["project"] in {
            "default", "my-first-model", "wings-system", "models-as-a-service"}:
        raise ValueError("Use a dedicated demo namespace")
    config["model"] = os.environ.get("WINGS_MAAS_MODEL", config["model"])
    for key, suffix in SKIP.items():
        flag = os.environ.get("WINGS_SKIP_" + suffix, "0")
        if flag not in ("0", "1"):
            raise ValueError(f"Invalid WINGS_SKIP_{suffix}")
        if flag == "1":
            features[key] = False
    if not features["maas"] and any(features[k] for k in ("agent", "playground", "evalhub")):
        raise ValueError("Agent, OGX and EvalHub require MaaS. Use --profile minimal or disable them.")
    if features["maas"] and config["model"] not in CATALOG["models"]:
        raise ValueError("WINGS_MAAS_MODEL not in catalog")
    return config


def upstream():
    value = os.environ.get("WINGS_MAAS_UPSTREAM_API_KEY")
    if value:
        return {"api-key": value}
    path = ROOT / f"manifests/secret-{UPSTREAM}.yaml"
    if not path.exists():
        raise ValueError(f"Provide WINGS_MAAS_UPSTREAM_API_KEY or {path}")
    values = objects(path)[0]["stringData"]
    if not values.get("api-key", "").strip():
        raise ValueError("Missing upstream api-key")
    return values


def stages(config):
    features = config["features"]
    yield "preflight"
    yield "operators"
    yield "foundation"
    if features["monitoring"]:
        yield "monitoring"
    if features["maas"]:
        yield "gateway"
        yield "catalog"
    if features["agent"]:
        yield "build"
    yield "demo"
    yield "workbench"
    yield "verify"
