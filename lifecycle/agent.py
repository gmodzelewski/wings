import json
import shutil
import tarfile
import tempfile
from pathlib import Path

from . import releases
from .cluster import ROOT, get, run, until

AGENT = "langgraph-react-agent"
CACHE = ROOT / ".cache/agentic-starter-kits"
SOURCE = "https://github.com/red-hat-data-services/agentic-starter-kits.git"
REVISION = "1ccd1ddb0e39a3b7e2bd7f4e60dce35c38a408e9"


def image(project):
    return f"image-registry.openshift-image-registry.svc:5000/{project}/{AGENT}"


def export_sources(target):
    if not CACHE.exists():
        CACHE.parent.mkdir(exist_ok=True)
        run("git", "clone", SOURCE, str(CACHE))
    git = ["git", "-C", str(CACHE)]
    if not run(*git, "rev-parse", "--verify", REVISION) == REVISION:
        raise RuntimeError(f"Missing agent revision {REVISION}")
    archive = target / "source.tar"
    run(*git, "archive", "-o", str(archive), REVISION, "agents/langgraph", "components/auth", "images")
    with tarfile.open(archive) as source:
        source.extractall(target, filter="data")
    return target / "agents/langgraph"


def build(state, target):
    ns = state.project
    resources = json.loads(run("oc", "new-build", "--strategy=docker", "--binary",
                               f"--name={AGENT}", "-n", ns, "--dry-run", "-o", "json"))
    for resource in resources["items"]:
        resource["metadata"]["namespace"] = ns
        state.ensure(resource)
    if state.data.get("agentRevision") == REVISION and get("istag", AGENT + ":latest", ns):
        return
    folder = export_sources(target) / "templates/react_agent"
    for path in ["images", "components/auth"]:
        shutil.copytree(target / path, folder / path)
    name = run("oc", "start-build", AGENT, "-n", ns, f"--from-dir={folder}", "-o", "name")
    print(f"Building {name}", flush=True)

    def complete():
        phase = get("build", name.split("/")[-1], ns)["status"]["phase"]
        if phase in ("Failed", "Error", "Cancelled"):
            raise RuntimeError(f"{name} {phase}, see oc logs -n {ns} {name}")
        return phase == "Complete"

    until(name, complete, 1200)
    state.data["agentRevision"] = REVISION
    state.save()


def deploy(state, model, base_url, revision):
    with tempfile.TemporaryDirectory() as directory:
        chart = export_sources(Path(directory)) / "deployment"
        template = chart / "templates/deployment.yaml"
        text = template.read_text()
        start = text.index("            {{- if .Values.secrets.apiKey }}")
        end = text.index("            {{- end }}", start) + len("            {{- end }}")
        template.write_text(text[:start] + """            - name: API_KEY
              valueFrom:
                secretKeyRef:
                  name: wings-maas-gateway-api-key
                  key: api-key""" + text[end:])
        env = dict(BASE_URL=base_url, MODEL_ID=model, WINGS_SECRET_REVISION=revision,
                   MLFLOW_TRACKING_URI="https://mlflow.redhat-ods-applications.svc:8443/mlflow",
                   MLFLOW_TRACKING_AUTH="kubernetes-namespaced", MLFLOW_WORKSPACE=state.project,
                   MLFLOW_TRACKING_SERVER_CERT_PATH="/var/run/secrets/kubernetes.io/serviceaccount/service-ca.crt",
                   MLFLOW_EXPERIMENT_NAME="wings-react-agent")
        values = dict(image=dict(repository=image(state.project), tag="latest"), env=env,
                      fullnameOverride=AGENT, openshift=dict(route=dict(enabled=False)))
        releases.install(state, AGENT, state.project, values, chart=chart)
