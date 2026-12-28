import json

import yaml

from .cluster import (APPS, INGRESS, KUADRANT, MONITORING, ROOT, document, get,
                      objects, ready, rollout, run, until)
from .foundation import decode, secret

DSC = ("dsc", "default-dsc", None)
DSCI = ("dsci", "default-dsci", None)
GATEWAY = "gateway.gateway.networking.k8s.io"
GATEWAY_NAME = "maas-default-gateway"


def enable(state, *components):
    for component in components:
        state.field(DSC, ["spec", "components", *component.split("."), "managementState"], "Managed")


def user_monitoring(state):
    ref = ("configmap", "cluster-monitoring-config", "openshift-monitoring")
    cm = get(*ref)
    if cm:
        payload = yaml.safe_load(cm.get("data", {}).get("config.yaml", "")) or {}
        if payload.get("enableUserWorkload") is not True:
            payload["enableUserWorkload"] = True
            state.field(ref, ["data", "config.yaml"], yaml.safe_dump(payload))
    else:
        state.ensure(document("ConfigMap", *ref[1:], data={"config.yaml": "enableUserWorkload: true\n"}))


def monitoring(state):
    config = get(*DSCI)["spec"]["monitoring"]
    settings = {
        "metrics": {"storage": {"size": "5Gi", "retention": "15d"}, "replicas": 1},
        "traces": {"storage": {"backend": "pv", "retention": "2160h"}, "sampleRatio": "0.1"},
        "usageLogs": {"storage": {"type": "s3", "secretName": "wings-usage-storage"}, "size": "1x.demo"},
    }
    for name, defaults in settings.items():
        if not config.get(name, {}).get("storage"):
            if name == "usageLogs":
                defaults["storage"].update(credentialMode="static")
                if not config.get(name):
                    state.field(DSCI, ["spec", "monitoring", name], defaults)
                    continue
            if name not in config:
                state.field(DSCI, ["spec", "monitoring", name], defaults)
                continue
            for field, value in defaults.items():
                if field not in config.get(name, {}):
                    state.field(DSCI, ["spec", "monitoring", name, field], value)


def mlflow(state):
    until("MLflow CRD", lambda: get("crd", "mlflows.mlflow.opendatahub.io"))
    if not get("mlflow", "mlflow"):
        storage = get("secret", "wings-usage-storage", MONITORING)
        secret(state, APPS, "wings-mlflow-storage", dict(
            AWS_ACCESS_KEY_ID=decode(storage, "access_key_id"),
            AWS_SECRET_ACCESS_KEY=decode(storage, "access_key_secret"),
            MLFLOW_S3_ENDPOINT_URL=decode(storage, "endpoint"), AWS_DEFAULT_REGION="us-east-1"))
        obj = objects("manifests/mlflow-dev.yaml")[0]
        obj["metadata"].pop("namespace")
        obj["spec"].update(artifactsDestination="s3://wings-mlflow/artifacts",
                           envFrom=[{"secretRef": {"name": "wings-mlflow-storage"}}])
        state.ensure(obj)


def gateway_host():
    return "maas-gateway." + get("ingress.config.openshift.io", "cluster")["spec"]["domain"]


def gateway(state):
    host = gateway_host()
    service = GATEWAY_NAME + "-openshift-ai-inference"
    for filename in ["maas-default-gateway-config", "maas-default-gateway", "maas-default-gateway-route"]:
        text = (ROOT / "manifests" / f"{filename}.yaml").read_text()
        text = text.replace("REPLACE_MAAS_GATEWAY_HOST", host).replace("my-first-model", state.project)
        text = text.replace("REPLACE_MAAS_GATEWAY_SERVICE", service)
        obj = yaml.safe_load(text)
        if obj["kind"] == "Gateway":
            obj["spec"]["gatewayClassName"] = "openshift-ai-inference"
        live = state.ensure(obj, shared=True)
        if obj["kind"] == "Route" and live["spec"]["host"] != host:
            raise RuntimeError("Existing MaaS route uses a different host")
    until("MaaS gateway programmed", lambda: ready(get(GATEWAY, GATEWAY_NAME, INGRESS), "Programmed"))
    until("MaaS gateway TLS", lambda: get("secret", "maas-default-gateway-service-tls", INGRESS))


def kuadrant(state):
    def components_ready():
        control = get("kuadrantcontrolplane", "default")
        components = (control or {}).get("status", {}).get("components", [])
        return components and all(c["ready"] for c in components)

    until("RHCL components", components_ready)
    current = json.loads(run("oc", "get", "kuadrant", "-A", "-o", "json"))["items"]
    if current and [(o["metadata"]["namespace"], o["metadata"]["name"]) for o in current] != [(KUADRANT, "kuadrant")]:
        raise RuntimeError("Check existing Kuadrant instances before installing MaaS")
    for obj in objects("manifests/kuadrant-dev.yaml"):
        state.ensure(obj, shared=True)
    ref = ("kuadrant", "kuadrant", KUADRANT)
    if any(c.get("reason") == "MissingDependency" for c in get(*ref).get("status", {}).get("conditions", [])):
        run("oc", "rollout", "restart", "deployment/kuadrant-operator-controller-manager", "-n", "openshift-operators")
        rollout("kuadrant-operator-controller-manager", "openshift-operators")
    until("Kuadrant", lambda: ready(get(*ref)))
    service = ("service", "authorino-authorino-authorization", KUADRANT)
    state.field(service, ["metadata", "annotations", "service.beta.openshift.io/serving-cert-secret-name"],
                "authorino-server-cert")
    until("Authorino TLS certificate", lambda: get("secret", "authorino-server-cert", KUADRANT))
    tls = {"enabled": True, "certSecretRef": {"name": "authorino-server-cert"}}
    authorino = ("authorino", "authorino", KUADRANT)
    current_tls = get(*authorino)["spec"].get("listener", {}).get("tls", {})
    if not all(current_tls.get(k) == v for k, v in tls.items()):
        state.field(authorino, ["spec", "listener", "tls"], tls)
    ca = "/var/run/secrets/kubernetes.io/serviceaccount/service-ca.crt"
    deploy = ("deployment", "authorino", KUADRANT)
    env = get(*deploy)["spec"]["template"]["spec"]["containers"][0].get("env", [])
    if not any(item.get("name") == "SSL_CERT_FILE" and item.get("value") == ca for item in env):
        run("oc", "set", "env", "deployment/authorino", "-n", KUADRANT,
            f"SSL_CERT_FILE={ca}", f"REQUESTS_CA_BUNDLE={ca}")
    rollout("authorino", KUADRANT)
    state.field(ref, ["spec", "observability", "enable"], True)
