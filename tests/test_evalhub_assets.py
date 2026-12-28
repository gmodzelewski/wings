from test_wings_cluster_scripts import CHECK_PY, WINGS_ROOT, _library_text, _run
import subprocess
import sys


def test_submit_evalhub_eval_run_supports_garak_and_v1_endpoint():
    script = WINGS_ROOT / "scripts" / "submit_evalhub_eval_run.sh"
    text = "\n".join((WINGS_ROOT / "scripts" / name).read_text() for name in (
        "submit_evalhub_eval_run.sh", "evalhub_submission.sh", "evalhub_mlflow.sh",
    ))
    assert "GARAK_BENCHMARKS=" in text
    assert "quick" in text
    assert 'provider_id": "garak"' in text
    assert "normalize_openai_endpoint" in text
    assert "*/v1" in text
    assert "wings-maas-upstream-api-key" in text
    assert "secret_ref" in text
    assert "MODEL_AUTH_SECRET" in text
    assert '"experiment"' in text
    assert "wings-evalhub-garak" in text
    assert "--experiment" in text
    assert "lower_is_better" in text
    assert "attack_success_rate" in text
    assert "infer_endpoint_kind" in text
    assert '"description"' in text
    assert "target:%s" in text
    assert "wait_and_log_mlflow_endpoint_params" in text
    assert "model_url" in text
    assert "target_endpoint_kind" in text
    assert "log-parameter" in text
    # Post-run MLflow param logging is script-side (curl from EvalHub pod; no python3 there).
    assert "runs/log-parameter" in text
    assert "base64" in text
    result = _run(script, "--help")
    assert result.returncode == 0, result.stderr
    assert "quick" in result.stdout
    assert "--provider" in result.stdout
    assert "--experiment" in result.stdout
    assert "--wait" in result.stdout
    assert "model_url" in result.stdout


def test_garak_demo_json_uses_evalhub_api_format():
    import json

    data = json.loads((WINGS_ROOT / "demo" / "evalhub" / "jobs" / "garak-demo.json").read_text())
    assert data["benchmarks"][0]["provider_id"] == "garak"
    assert data["benchmarks"][0]["id"] == "quick"
    assert data["model"]["url"].endswith("/v1")
    assert data["experiment"]["name"] == "wings-evalhub-garak"
    assert data["benchmarks"][0]["primary_score"]["lower_is_better"] is True
    assert data["benchmarks"][0]["primary_score"]["metric"] == "attack_success_rate"
    assert data["pass_criteria"]["threshold"] == 0.3
    assert "description" in data
    assert "tags" in data
    assert "garak" in data["tags"]
    assert any(t.startswith("target:") for t in data["tags"])
    assert "model_url" in data["notes"]
    assert "target_endpoint_kind" in data["notes"]


def test_prepare_reuses_existing_evalhub_job(monkeypatch):
    from types import SimpleNamespace
    from lifecycle import evaluation
    state = SimpleNamespace(project="test", data={"evaluation": "owned-job"})
    calls = []

    def completed(project, path):
        calls.append((project, path))
        return {"status": {"state": "completed"}}

    monkeypatch.setattr(evaluation, "request", completed)
    evaluation.prepare(state)
    assert calls == [("test", "/owned-job")]


def test_evalhub_garak_walkthrough_documents_v1_endpoint():
    text = (WINGS_ROOT / "walkthrough" / "05-evalhub-garak.md").read_text()
    assert "404 Not Found" in text
    assert "/v1" in text
    assert "submit_evalhub_eval_run.sh --benchmark quick" in text
    assert "List view vs detail" in text
    assert "**Completed**" in text and "attack success rate" in text.lower()
    assert "run ID: None" in text
    assert "GenAI → Traces" in text
    assert "wings-evalhub-garak" in text
    assert "lower_is_better" in text
    assert "target:unguarded" in text
    assert "model_url" in text
    assert "target_endpoint_kind" in text


def test_configmap_manifest_has_endpoint_hostname():
    text = (WINGS_ROOT / "manifests" / "configmap-wings-llm-endpoint.yaml").read_text()
    assert "llama-32-3b-instruct-predictor.my-first-model.svc.cluster.local" in text
    assert "openai_base_url" in text


def test_instantiate_servingruntime_sets_name_and_namespace():
    sys.path.insert(0, str(WINGS_ROOT / "scripts"))
    from instantiate_servingruntime import servingruntime_from_template

    template = {
        "parameters": [{"name": "NAME", "value": "placeholder"}],
        "objects": [
            {
                "kind": "ServingRuntime",
                "metadata": {"name": "${NAME}", "namespace": "redhat-ods-applications"},
                "spec": {"containers": [{"image": "registry.example/vllm:${NAME}"}]},
            }
        ],
    }
    runtime = servingruntime_from_template(template, "llama-32-3b-instruct", "my-first-model")
    assert runtime["metadata"]["name"] == "llama-32-3b-instruct"
    assert runtime["metadata"]["namespace"] == "my-first-model"
    assert "llama-32-3b-instruct" in runtime["spec"]["containers"][0]["image"]


def test_inferenceservice_manifest_has_catalog_storage():
    text = (WINGS_ROOT / "manifests" / "inferenceservice-llama-32-3b-instruct.yaml").read_text()
    assert "oci://quay.io/redhat-ai-services/modelcar-catalog:llama-3.2-3b-instruct" in text
    assert "nvidia.com/gpu" in text
    assert "runtime: llama-32-3b-instruct" in text
    assert "tool-call-parser" in text


def test_judge_secret_is_empty_key_and_workbench_references_it():
    secret = (WINGS_ROOT / "manifests" / "secret-wings-judge-llm.example.yaml").read_text()
    workbench = (WINGS_ROOT / "manifests" / "workbench-wings-demo.yaml").read_text()
    assert "name: wings-judge-llm" in secret
    assert "JUDGE_BASE_URL:" in secret
    assert "/gpt-oss-120b/v1" in secret
    assert "maas.redhatworkshops.io" not in secret
    assert "JUDGE_MODEL:" in secret
    assert "gpt-oss-120b" in secret
    assert "MAAS_MODEL:" in secret
    assert "llama-32-3b-instruct" in secret
    assert "MAAS_BASE_URL:" in secret
    assert "MAAS_API_KEY:" in secret
    assert 'JUDGE_API_KEY: ""' in secret
    assert "sk-" not in secret
    assert "mountPath: /etc/wings-judge-llm" not in workbench
    assert workbench.count("secretKeyRef:") == 6
    assert "mountPath: /etc/wings-maas-upstream-api-key" not in workbench
    assert "secretName: wings-maas-upstream-api-key" not in workbench
    assert "envFrom:" not in workbench
