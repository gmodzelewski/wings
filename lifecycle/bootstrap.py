from . import foundation, observability, operators, platform
from .cluster import (APPS, INFRA, INGRESS, MONITORING, ROOT, TENANT, document,
                      get, items, ready, rollout, run, until)
from .profile import upstream


def preflight(config):
    version = get(*platform.DSC)["status"]["release"]["version"]
    if not version.startswith("3.6."):
        raise RuntimeError(f"Expected RHOAI 3.6.x, found {version}")
    if not get(*platform.DSCI):
        raise RuntimeError("Missing default-dsci")
    run("helm", "version", "--short")
    if config["features"]["maas"]:
        upstream()
        if not get("gatewayclass", "openshift-ai-inference"):
            raise RuntimeError("Missing GatewayClass openshift-ai-inference")
    if config["features"]["monitoring"] and not get("crd", "certificates.cert-manager.io"):
        raise RuntimeError("Install cert-manager first")
    print(f'{run("oc", "whoami", "--show-server")} RHOAI {version} project {config["project"]}')


def install_operators(state, features):
    packages = operators.PACKAGES[:4] if features["monitoring"] else []
    if features["agent"]:
        packages.append("agent-sandbox")
    if features["maas"]:
        packages.append("connectivity-link")
    operators.install_operators(state, packages)


def setup(state, features):
    state.ensure(document("Namespace", state.project), shared=True)
    state.field(("namespace", state.project, None), ["metadata", "labels", "opendatahub.io/dashboard"], "true")
    platform.enable(state, "mlflowoperator", "workbenches")
    for option, component in (("mcp", "mcplifecycleoperator"), ("playground", "ogx"), ("evalhub", "trustyai")):
        if features[option]:
            platform.enable(state, component)
    foundation.foundation(state, monitoring=True, maas=features["maas"])
    platform.mlflow(state)
    rollout("mlflow", APPS)
    flags = []
    if features["maas"]:
        flags.extend(["modelAsService", "aiAssetCustomEndpoints"])
    if features["agent"]:
        flags.extend(["agentsCatalog", "agentOps", "agentConfigManagement", "genAiTracing"])
    if features["playground"]:
        flags.append("genAiStudio")
    if features["mcp"]:
        flags.append("mcpCatalog")
    if features["evalhub"]:
        flags.append("disableLMEval")
    observability.dashboard(state, flags)


def refresh(resource, name, ns=None):
    args = ["oc", "annotate", resource, name]
    if ns:
        args.extend(["-n", ns])
    run(*args, "wings.demo/recheck=true", "--overwrite")
    run(*args, "wings.demo/recheck-")


def check_monitoring():
    return run("bash", str(ROOT / "scripts/verify_monitoring_dashboards.sh"), APPS, MONITORING)


def monitoring(state):
    platform.user_monitoring(state)
    observability.authorize_monitoring(state)
    platform.monitoring(state)
    ref = ("monitoring.services.platform.opendatahub.io", "default-monitoring")
    restarted = False

    def available():
        nonlocal restarted
        obj = get(*ref)
        if ready(obj):
            return True
        conditions = (obj or {}).get("status", {}).get("conditions", [])
        if not restarted and any("cert-manager is not available" in c.get("message", "") for c in conditions):
            ns = "openshift-opentelemetry-operator"
            if not any(e["ref"] == [operators.SUB, "opentelemetry-product", ns]
                       for e in state.data["entries"]):
                raise RuntimeError("Shared OpenTelemetry webhook does not see cert-manager. Check its RBAC and restart it.")
            account = f"system:serviceaccount:{ns}:opentelemetry-operator-controller-manager"
            run("oc", "auth", "can-i", "create", "certificates.cert-manager.io", "-A", "--as=" + account)
            for pod in items("pod", ns):
                meta = pod["metadata"]
                if meta["labels"].get("app.kubernetes.io/name") == "opentelemetry-operator":
                    run("oc", "delete", "pod", meta["name"], "-n", ns, "--timeout=120s")
                    run("oc", "wait", "pod", "-n", ns, "-l", "app.kubernetes.io/name=opentelemetry-operator",
                        "--for=condition=Ready", "--timeout=180s")
            restarted = True
            refresh(*ref)
        return False

    if not ready(get("kserve", "default-kserve")):
        refresh("kserve", "default-kserve")
    until("monitoring stack", available, 1200)
    observability.dashboard(state, ["observabilityDashboard"])
    if not ready(get("dashboard", "default-dashboard"), "ObservabilityAvailable"):
        refresh("dashboard", "default-dashboard")
    for kind in ("persesdashboard", "persesdatasource"):
        for resource in items(kind, MONITORING):
            if (resource["metadata"]["name"].startswith(("dashboard-", "usage-logs-", "data-science-"))
                    and not ready(resource, "Available")):
                refresh(kind, resource["metadata"]["name"], MONITORING)
    print(check_monitoring())


def gateway(state, features):
    platform.kuadrant(state)
    platform.gateway(state)
    platform.enable(state, "aigateway", "aigateway.modelsAsAService")
    rollout("maas-api", INFRA)
    until("MaaS policy", lambda: ready(get("authpolicy", "maas-gateway-auth", INGRESS), "Enforced"))
    ref = ("maastenantconfig", "default-tenant", TENANT)
    until("MaaS tenant", lambda: ready(get(*ref)))
    if features["monitoring"]:
        state.field(ref, ["spec", "telemetry", "enabled"], True)
        state.field(ref, ["spec", "telemetry", "logs", "captureUser"], True)
