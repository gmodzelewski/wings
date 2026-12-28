import tempfile
from pathlib import Path

from . import agent, bootstrap, catalog, evaluation, models, platform, releases, workbench
from .cluster import APPS, get, ready, rollout, until
from .foundation import database
from .profile import stages


def track_storage(state):
    ref = ["pvc", "wings-ogx-pvc", state.project]
    volume = until("OGX storage", lambda: get(*ref))
    meta = volume["metadata"]
    server = get("ogxserver", "wings-ogx", state.project)
    if (meta["labels"].get("app.kubernetes.io/managed-by") != "ogx-operator" or
            meta["creationTimestamp"] < server["metadata"]["creationTimestamp"]):
        raise RuntimeError("Cannot establish OGX volume ownership")
    existing = next((e for e in state.data["entries"] if e["ref"] == ref), None)
    if not existing:
        state.record("generated", ref, uid=meta["uid"])
    elif existing["uid"] != meta["uid"]:
        raise RuntimeError("OGX PVC was replaced")


def deploy(state, config, endpoint):
    state.scope = "demo"
    features = config["features"]
    model = config["model"]
    base, revision = endpoint
    if features["playground"]:
        if ("wings-demo" not in state.data["releases"]
                and get("pvc", "wings-ogx-pvc", state.project)):
            raise RuntimeError("Pre-existing OGX storage")
        database(state, state.project, "ogx")
    values = dict(baseUrl=base, model=model, credentialsRevision=revision,
                  agentImage=agent.image(state.project) + ":latest", features=features)
    releases.install(state, "wings-demo", state.project, values)
    if features["playground"]:
        track_storage(state)
    if features["agent"]:
        agent.deploy(state, model, base, revision)


def verify(state, features):
    if not state.data or "wings-demo" not in state.data["releases"]:
        raise RuntimeError("No demo in inventory")
    for entry in state.data["releases"].values():
        releases.verify_release(entry, required=True)
    for resource, name in (platform.DSC[:2], platform.DSCI[:2]):
        until(name, lambda: ready(get(resource, name)))
    rollout("mlflow", APPS)
    if features["monitoring"]:
        print(bootstrap.check_monitoring())
    if features["playground"]:
        rollout("wings-ogx", state.project)
    if features["evalhub"]:
        rollout("evalhub", state.project)
        evaluation.request(state.project)
    if features["agent"]:
        rollout(agent.AGENT, state.project)
        until("Sandbox agent", lambda: ready(get("pod", "wings-react-agent-sbx", state.project)))
    workbench.verify(state.project, features)


def install(state, config):
    features = config["features"]
    if state.data.get("config") not in (None, config):
        raise RuntimeError("Profile changed. Uninstall the current demo before switching profiles.")
    state.data.update(config=config, completed=["preflight"])
    state.save()
    endpoint = ("", "")
    for stage in stages(config):
        if stage == "preflight":
            continue
        print(f"== {stage} ==")
        if stage == "operators":
            bootstrap.install_operators(state, features)
        elif stage == "foundation":
            bootstrap.setup(state, features)
        elif stage == "monitoring":
            bootstrap.monitoring(state)
        elif stage == "gateway":
            bootstrap.gateway(state, features)
        elif stage == "catalog":
            endpoint = catalog.install(state, config["model"])
        elif stage == "build":
            state.scope = "build"
            with tempfile.TemporaryDirectory() as directory:
                agent.build(state, Path(directory))
        elif stage == "demo":
            deploy(state, config, endpoint)
        elif stage == "workbench":
            workbench.configure(state.project)
        elif stage == "verify":
            verify(state, features)
        else:
            raise ValueError(f"Unknown stage {stage}")
        state.data["completed"].append(stage)
        state.save()


def prepare(state, features):
    if features["evalhub"]:
        evaluation.prepare(state)
        script = Path(__file__).with_name("evaluation_card.py")
        print(workbench.execute(state.project, "python3", "-", state.data["evaluation"],
                                body=script.read_text()))
    models.backup("stop", optional=True)


def uninstall(state, remove_build=True):
    if not state.data:
        print("No WINGS inventory. Nothing removed.")
        return
    state.verify_owned({"demo", "catalog", "build"} if remove_build else {"demo", "catalog"})
    for entry in state.data["releases"].values():
        if entry["scope"] != "platform":
            releases.verify_release(entry)
    if state.data.get("evaluation"):
        evaluation.clean(state)
    releases.remove(state, agent.AGENT)
    releases.remove(state, "wings-demo")
    state.rollback("demo")
    catalog.revoke(state)
    releases.remove(state, "wings-catalog")
    state.rollback("catalog")
    if remove_build:
        state.rollback("build")
        state.data.pop("agentRevision", None)
    state.data.pop("config", None)
    state.data["completed"] = []
    state.save()
    print("Demo removed. Platform and shared namespaces retained.")
