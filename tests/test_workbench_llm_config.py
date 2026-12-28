"""Secret references, configuration changes and rollout readiness."""

import base64
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from configure_workbench_llm import (
    REVISION_ENV, SECRET_KEYS, configuration_patch, has_secret_references,
    pod_matches_revision, secret_revision,
)


def notebook():
    return {"metadata": {"resourceVersion": "42"}, "spec": {"template": {"spec": {
        "containers": [{"name": "proxy", "env": []}, {"name": "wings-demo", "env": [
            {"name": "CUSTOM_SETTING", "value": "preserved"},
            {"name": "JUDGE_API_KEY", "value": "stale-inline-value"},
        ]}], "volumes": [{"name": "user-volume"}],
    }}}}


def configured_notebook(revision="revision-1"):
    source = notebook()
    patch = configuration_patch(source, "wings-demo", revision)
    source["spec"]["template"]["spec"]["containers"][1]["env"] = patch[1]["value"]
    return source


def test_configure_preserves_other_settings_and_never_embeds_key_values():
    source = notebook()
    original = deepcopy(source)
    patch = configuration_patch(source, "wings-demo", "revision-1")
    assert source == original
    assert patch[0] == {"op": "test", "path": "/metadata/resourceVersion", "value": "42"}
    assert patch[1]["path"] == "/spec/template/spec/containers/1/env"
    assert {"name": "CUSTOM_SETTING", "value": "preserved"} in patch[1]["value"]
    assert "stale-inline-value" not in json.dumps(patch)
    assert "secretKeyRef" in json.dumps(patch)
    assert len(patch) == 2


def test_configure_is_idempotent_and_rotations_update_pod_spec():
    source = configured_notebook()
    assert has_secret_references(source, "wings-demo")
    assert configuration_patch(source, "wings-demo", "revision-1") == []
    patch = configuration_patch(source, "wings-demo", "revision-2")
    assert {"name": REVISION_ENV, "value": "revision-2"} in patch[1]["value"]


def test_incomplete_secret_references_are_rejected():
    source = configured_notebook()
    source["spec"]["template"]["spec"]["containers"][1]["env"].pop(1)
    assert not has_secret_references(source, "wings-demo")


def test_secret_revision_tracks_value_changes_without_exposing_values():
    secret = {"data": {key: base64.b64encode(key.encode()).decode() for key in SECRET_KEYS}}
    revision = secret_revision(secret)
    secret["data"]["JUDGE_API_KEY"] = base64.b64encode(b"new-key").decode()
    assert secret_revision(secret) != revision
    assert len(revision) == 64


def test_readiness_rejects_previous_revision_and_other_containers():
    pod = {"metadata": {"name": "wings-demo-0"}, "spec": {
        "containers": [{"name": "wings-demo", "env": [{"name": REVISION_ENV, "value": "new"}]}],
    }, "status": {"phase": "Running", "containerStatuses": [{"ready": True}]}}
    assert pod_matches_revision(pod, "wings-demo", "new")
    assert not pod_matches_revision(pod, "wings-demo", "old")
    assert not pod_matches_revision(pod, "other-workbench", "new")
    pod["status"]["containerStatuses"][0]["ready"] = False
    assert not pod_matches_revision(pod, "wings-demo", "new")


def test_installer_refreshes_environment_after_maas_secret_update():
    from lifecycle.profile import load, stages
    order = list(stages(load("presentation")))
    assert order.index("catalog") < order.index("demo") < order.index("workbench")
    source = (ROOT / "charts/wings-demo/templates/workbench-wings-demo.yaml").read_text()
    assert ".Values.credentialsRevision" in source and source.count("secretKeyRef:") == 6
