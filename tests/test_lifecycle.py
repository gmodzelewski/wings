import json
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import yaml

from lifecycle import catalog, demo, ownership, profile, releases
from lifecycle.cluster import ROOT, lookup, set_field


def render(chart, **values):
    output = subprocess.check_output(
        ["helm", "template", chart, str(ROOT / "charts" / chart), "-n", "demo-test", "-f", "-"],
        input=json.dumps(values), text=True)
    return [doc for doc in yaml.safe_load_all(output) if doc]


def test_catalog_is_complete():
    objects = render("wings-catalog")
    expected = set(catalog.CATALOG["models"])
    assert len(expected) == 5
    for kind in ("ExternalModel", "ExternalProvider", "MaaSModelRef"):
        assert expected == {o["metadata"]["name"] for o in objects if o["kind"] == kind}
    for obj in objects:
        if obj["kind"] in ("MaaSAuthPolicy", "MaaSSubscription"):
            assert obj["metadata"]["namespace"] == "models-as-a-service"
            assert expected == {ref["name"] for ref in obj["spec"]["modelRefs"]}
            assert {ref["namespace"] for ref in obj["spec"]["modelRefs"]} == {"demo-test"}


def test_minimal_has_no_model_dependency():
    config = profile.load("minimal")
    assert set(profile.stages(config)).isdisjoint({"catalog", "build", "gateway", "monitoring"})
    objects = render("wings-demo", features=config["features"])
    assert {o["kind"] for o in objects} == {"ServiceAccount", "Notebook", "PersistentVolumeClaim"}
    assert "secretKeyRef" not in json.dumps(objects)


def test_presentation_routes_and_secrets():
    objects = render("wings-demo", baseUrl="https://maas.example/demo-test/model/v1",
                     credentialsRevision="123", agentImage="image")
    docs = {o["kind"]: o for o in objects}
    assert "Secret" not in docs
    assert "Route" not in docs
    assert docs["EvalHub"]["spec"]["env"][0]["value"].startswith("https://mlflow.")
    assert "https://maas.example/v1" in json.dumps(docs["OGXServer"])
    assert "wings-maas-gateway-api-key" in json.dumps(docs["Sandbox"])
    env = docs["Notebook"]["spec"]["template"]["spec"]["containers"][0]["env"]
    assert sum("valueFrom" in entry for entry in env) == 6
    assert {"name": "WINGS_SECRET_REVISION", "value": "123"} in env


def test_invalid_profile_stops_before_cluster_access(monkeypatch):
    monkeypatch.setenv("WINGS_SKIP_MAAS", "1")
    with pytest.raises(ValueError, match="require MaaS"):
        profile.load("presentation")


def test_offline_plan_does_not_call_cluster(monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    result = subprocess.check_output([str(ROOT / "wings"), "plan"], text=True)
    order = yaml.safe_load(result)["stages"]
    assert order.index("gateway") < order.index("catalog") < order.index("demo")


def test_field_creation_preserves_siblings():
    source = {"spec": {"monitoring": {"namespace": "shared"}}}
    assert set_field(source, ["spec", "monitoring", "traces", "sampleRatio"], "0.1") == {
        "op": "add", "path": "/spec/monitoring/traces", "value": {"sampleRatio": "0.1"}}
    assert lookup(source, ["spec", "monitoring", "traces"]) == {}
    assert set_field({"metadata": {"labels": {}}}, ["metadata", "labels", "a/b"], "x")[
        "path"] == "/metadata/labels/a~1b"


@pytest.mark.parametrize("uid,label", [("wrong", "ours"), ("original", "foreign")])
def test_teardown_checks_owner_before_deletion(monkeypatch, uid, label):
    state = object.__new__(ownership.Inventory)
    state.data = dict(id="ours", entries=[dict(scope="demo", ref=["secret", "db", "ns"],
                                               action="created", uid="original")])
    monkeypatch.setattr(ownership, "get", lambda *args: {
        "metadata": {"uid": uid, "labels": {ownership.OWNER: label}}})
    deleted = Mock()
    monkeypatch.setattr(ownership, "run", deleted)
    with pytest.raises(RuntimeError):
        demo.uninstall(state)
    deleted.assert_not_called()


def test_release_revision_guard(monkeypatch):
    monkeypatch.setattr(releases, "helm_status", lambda name, namespace: {"revision": "3"})
    with pytest.raises(RuntimeError, match="revision changed"):
        releases.verify_release(dict(name="demo", namespace="ns", revision="2"))


def test_no_inventory_never_deletes(monkeypatch):
    deleted = Mock()
    monkeypatch.setattr(releases, "remove", deleted)
    demo.uninstall(SimpleNamespace(data=None))
    deleted.assert_not_called()


def test_demo_teardown_order(monkeypatch):
    calls = []
    state = SimpleNamespace(data={"releases": {}}, verify_owned=Mock(), save=Mock(),
                            rollback=lambda scope: calls.append(scope))
    monkeypatch.setattr(releases, "remove", lambda state, name: calls.append(name))
    monkeypatch.setattr(catalog, "revoke", lambda state: calls.append("key"))
    demo.uninstall(state)
    assert calls == ["langgraph-react-agent", "wings-demo", "demo", "key", "wings-catalog",
                     "catalog", "build"]


def test_processing_change_only_applies_to_resolved_demo_routes():
    def patch(name):
        mode = {"processing_mode": {"request_body_mode": "BUFFERED"}}
        config = {"envoy.filters.http.ext_proc.external-model": {"overrides": mode}}
        return dict(match=dict(routeConfiguration=dict(vhost=dict(route=dict(name=name)))),
                    patch=dict(value=dict(typed_per_filter_config=config)))

    own = patch("project.external-model-qwen-test.2")
    other = patch("project.external-model-qwen-test-foreign.2")
    source = dict(apiVersion="networking.istio.io/v1alpha3",
                  spec=dict(workloadSelector={}, priority=20, configPatches=[own, other]))
    state = SimpleNamespace(ensure=Mock())
    catalog.align_processing(state, source, {"project.external-model-qwen-test"})
    output = state.ensure.call_args.args[0]
    assert output["spec"]["configPatches"] == [own]
    assert "NONE" in json.dumps(own)
    assert "BUFFERED" in json.dumps(other)


def test_minimal_does_not_remove_existing_maas_storage(monkeypatch):
    from lifecycle import foundation
    from lifecycle.cluster import APPS
    state = SimpleNamespace(data={"entries": [{"ref": ["secret", "wings-maas-postgres", APPS]}]})
    install = Mock()
    monkeypatch.setattr(releases, "install", install)
    monkeypatch.setattr(foundation, "secret", Mock())
    monkeypatch.setattr(foundation, "rollout", Mock())
    monkeypatch.setattr(foundation, "until", Mock())
    foundation.foundation(state, maas=False)
    assert install.call_args.args[-1]["postgres"] is True


def test_foreign_inventory_is_rejected(monkeypatch):
    metadata = dict(cluster="different", project="demo-test")
    objects = {"clusterversion": {"spec": {"clusterID": "actual"}},
               "configmap": {"data": {"inventory": json.dumps(metadata)}}}
    monkeypatch.setattr(ownership, "get", lambda kind, *args: objects[kind])
    with pytest.raises(RuntimeError, match="another cluster"):
        ownership.Inventory("demo-test", initialize=True)


def test_backup_namespace_cannot_be_demo_project(monkeypatch):
    monkeypatch.setenv("WINGS_PROJECT", "my-first-model")
    with pytest.raises(ValueError, match="dedicated"):
        profile.load("presentation")


def test_evaluation_card_must_match_finished_job_and_metrics():
    from lifecycle.evaluation_card import verify_card
    benchmark = dict(id="arc_easy", status="completed", metrics={"acc": 0.5, "acc_norm": 0.5})
    card = dict(metadata=dict(evaluation_job_id="ours"),
                results=dict(status=dict(state="completed"), benchmarks=[benchmark]))
    verify_card(card, "ours", 0.5)
    with pytest.raises(RuntimeError, match="Unexpected evaluation ID"):
        verify_card(card, "other", 0.5)
    with pytest.raises(RuntimeError, match="score differs"):
        verify_card(card, "ours", 1.0)
    benchmark["status"] = "running"
    with pytest.raises(RuntimeError, match="completed ARC"):
        verify_card(card, "ours", 0.5)
