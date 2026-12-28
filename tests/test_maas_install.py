"""MaaS governance and installer failure propagation regressions."""

import re
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from render_maas_governance import governance


def test_default_governance_pairs_every_catalog_model():
    models = [p.stem.removeprefix("maas-modelref-") for p in (ROOT / "manifests").glob("maas-modelref-*.yaml")]
    docs = (ROOT / "manifests/maas-auth-subscription-redhat-maas.yaml").read_text().split("---")
    for doc in docs:
        assert set(re.findall(r"^    - name: (\S+)$", doc, re.MULTILINE)) == set(models)


def test_governance_supports_catalog_override():
    docs = governance("another-project", "tenant", "selected", ["qwen38-27b", "qwen38-27b"])["items"]
    for doc in docs:
        assert doc["metadata"]["namespace"] == "tenant"
        assert doc["metadata"]["name"] == "selected"
        assert len(doc["spec"]["modelRefs"]) == 1
        assert doc["spec"]["modelRefs"][0]["namespace"] == "another-project"


@pytest.mark.parametrize("failure", ["enable_maas_operator", "ensure_authorino_tls", "bootstrap_maas_upstream_secret", "apply_maas_manifests", "wait_for_maas_modelref_ready"])
def test_install_stops_on_required_maas_failure(failure):
    functions = ["enable_maas_operator", "ensure_kuadrant", "wait_for_authorino_resources", "ensure_authorino_tls", "wait_for_kuadrant_ready", "ensure_maas_postgres", "wait_for_maas_crds", "wait_for_maas_namespace", "ensure_maas_gateway", "patch_maas_gateway_tls", "ensure_maas_gateway_route", "wait_for_pod_grep", "bootstrap_maas_upstream_secret", "apply_maas_manifests", "reconcile_maas_subscription", "wait_for_maas_modelref_ready"]
    script = 'source "$1"\n'
    script += "oc() { return 0; }\n"
    script += "\n".join(f"{name}() {{ return {17 if name == failure else 0}; }}" for name in functions)
    script += '\nenable_maas\necho UNEXPECTED_SUCCESS\n'
    result = subprocess.run(["bash", "-c", script, "test", str(ROOT / "scripts/wings_lib.sh")], capture_output=True, text=True)
    assert result.returncode == 17, result.stdout + result.stderr
    assert "UNEXPECTED_SUCCESS" not in result.stdout


def test_failed_gateway_probe_does_not_overwrite_judge_secret():
    script = '''source "$1"
maas_inference_probe() { return 1; }
oc() { echo UNEXPECTED_SECRET_WRITE; }
patch_judge_secret_for_maas https://maas.example/v1 sk-oai-test
'''
    result = subprocess.run(["bash", "-c", script, "test", str(ROOT / "scripts/wings_lib.sh")], capture_output=True, text=True)
    assert result.returncode != 0
    assert "UNEXPECTED_SECRET_WRITE" not in result.stdout
