import json
from pathlib import Path

from .catalog import CATALOG
from .cluster import ROOT, get, ready, run, until

POD = "wings-demo-0"


def execute(ns, *command, body=None, timeout=600):
    return run("oc", "exec", "-i", "-n", ns, POD, "-c", "wings-demo", "--",
               *command, body=body, timeout=timeout)


def sources():
    files = []
    for pattern in ("agent-tracing/*.py", "agent-tracing/requirements.txt", "notebooks/*.ipynb"):
        files.extend((ROOT / "demo").glob(pattern))
    return {str(path.relative_to(ROOT)): path.read_text() for path in files}


SYNC = """
import json, pathlib, subprocess, sys
files = json.load(sys.stdin)
marker = pathlib.Path(".git/wings-demo-installed")
if not marker.exists():
    for name in files:
        if subprocess.check_output(["git", "status", "--porcelain", "--", name]):
            raise SystemExit("Workbench changes detected in " + name)
    for name, text in files.items():
        path = pathlib.Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    marker.touch()
"""


def configure(ns):
    until("workbench", lambda: ready(get("pod", POD, ns)), 1200)
    execute(ns, "python3", "-c", SYNC, body=json.dumps(sources()))
    requirements = ROOT / "demo/agent-tracing/requirements.txt"
    print("Installing workbench dependencies", flush=True)
    execute(ns, "python3", "-m", "pip", "install", "-q", "-r", "/dev/stdin",
            "--extra-index-url", "https://pypi.org/simple", body=requirements.read_text(), timeout=1200)


def verify(ns, features):
    if features["maas"]:
        script = (ROOT / "scripts/verify_workbench_maas.py").read_text()
        print(execute(ns, "python3", "-", *CATALOG["models"], body=script, timeout=2000))
    script = (Path(__file__).parent / "smoke.py").read_text()
    print(execute(ns, "python3", "-", ns, json.dumps(features), body=script))
