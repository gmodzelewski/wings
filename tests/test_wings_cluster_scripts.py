"""Tests for WINGS cluster install, uninstall, and check scripts."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

WINGS_ROOT = Path(__file__).resolve().parent.parent
INSTALL = WINGS_ROOT / "scripts" / "install.sh"
UNINSTALL = WINGS_ROOT / "scripts" / "uninstall.sh"
CHECK = WINGS_ROOT / "scripts" / "check.sh"
CHECK_PY = WINGS_ROOT / "scripts" / "check_demo.py"



def _library_text():
    return "\n".join((WINGS_ROOT / "scripts" / name).read_text() for name in (
        "wings_lib.sh", "maas_bootstrap.sh", "garak_demo.sh",
    ))


def _run(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(script), *args],
        check=False,
        capture_output=True,
        text=True,
    )


def test_workbench_clones_public_wings_repo():
    text = (WINGS_ROOT / "manifests" / "workbench-wings-demo.yaml").read_text()
    assert "https://github.com/gmodzelewski/wings.git" in text
    assert "--ServerApp.root_dir=/opt/app-root/src/wings" not in text
    assert "workingDir: /opt/app-root/src/wings" in text
    assert "initContainers:" in text
    assert INSTALL.is_file(), "missing scripts/install.sh"
    assert UNINSTALL.is_file(), "missing scripts/uninstall.sh"
    assert CHECK.is_file(), "missing scripts/check.sh"
    assert (WINGS_ROOT / "check.sh").is_file(), "missing check.sh"


def test_scripts_are_valid_bash():
    scripts = (
        INSTALL,
        UNINSTALL,
        CHECK,
        WINGS_ROOT / "scripts" / "install_react_agent.sh",
        WINGS_ROOT / "scripts" / "uninstall_react_agent.sh",
        WINGS_ROOT / "scripts" / "submit_evalhub_eval_run.sh",
        WINGS_ROOT / "scripts" / "prestage_garak_before_after.sh",
        WINGS_ROOT / "scripts" / "rotate_maas_upstream_key.sh",
        WINGS_ROOT / "scripts" / "verify_hf_gated_access.sh",
    )
    for script in scripts:
        assert script.is_file(), f"missing {script}"
        result = subprocess.run(
            ["bash", "-n", str(script)],
            check=False,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, f"{script.name}: {result.stderr}"


def test_install_help_documents_profiles():
    result = _run(INSTALL, "--help")
    assert result.returncode == 0, result.stderr
    text = result.stdout.lower()
    assert "--skip-llm" in text
    assert "--prepare" in text and "--profile" in text
    assert "--warmup" not in text
    assert "--dry-run" not in text
    assert "--force-llm" not in text
    assert "--prestage-evalhub" not in text


def test_uninstall_help_documents_all_only():
    result = _run(UNINSTALL, "--help")
    assert result.returncode == 0, result.stderr
    text = result.stdout.lower()
    assert "--all" in text
    assert "build" in text and "--profile" in text
    assert "--dry-run" not in text
    assert "--purge-llm" not in text
    assert "--purge-evalhub" not in text
    assert "--yes" not in text


def test_react_agent_manifests_and_install_uninstall_wiring():
    lib = _library_text()
    assert "deploy_react_agent" in lib
    assert "ensure_agent_sandbox_operator" in lib
    assert "purge_react_agent_resources" in lib
    assert "purge_agent_sandbox_operator" in lib
    assert "WINGS_SKIP_AGENT" in lib

    operator = (WINGS_ROOT / "manifests" / "agent-sandbox-operator.yaml").read_text()
    assert "name: agent-sandbox-operator" in operator
    assert "channel: preview-0.9" in operator
    assert "agent-sandbox-system" in operator
    assert "kind: OperatorGroup" in operator
    assert "app.kubernetes.io/part-of: wings-demo" in operator

    sandbox = (WINGS_ROOT / "manifests" / "agent-react-sandbox.yaml").read_text()
    assert "kind: Sandbox" in sandbox
    assert "wings-react-agent-sbx" in sandbox
    assert 'opendatahub.io/dashboard: "true"' in sandbox
    assert "opendatahub.io/agent-profile-id: 7c9e6679-7425-40de-944b-e07fc1f90ae7" in sandbox
    assert "llama-32-3b-instruct" in sandbox
    assert "langgraph-react-agent:latest" in sandbox
    assert "MLFLOW_TRACKING_URI" in sandbox
    assert "MLFLOW_TRACKING_AUTH" in sandbox
    assert "kubernetes-namespaced" in sandbox
    assert "wings-react-agent" in sandbox  # experiment name

    rbac = (WINGS_ROOT / "manifests" / "agent-react-mlflow-rbac.yaml").read_text()
    assert "kind: RoleBinding" in rbac
    assert "name: wings-react-agent-mlflow" in rbac
    assert "mlflow-operator-mlflow-integration" in rbac
    assert "name: default" in rbac
    assert "agent-react-mlflow-rbac.yaml" in lib
    assert "apply_react_agent_mlflow_rbac" in lib
    assert "MLFLOW_TRACKING_URI=" in lib
    assert "MLFLOW_TRACKING_AUTH=kubernetes-namespaced" in lib
    assert "WINGS_REACT_AGENT_MLFLOW_EXPERIMENT" in lib
    assert "predictor.${PROJECT}.svc.cluster.local:8080/v1" in lib
    assert "llama-32-3b-instruct-predictor.my-first-model.svc.cluster.local:8080/v1" in sandbox

    route = (WINGS_ROOT / "manifests" / "agent-react-sandbox-route.yaml").read_text()
    assert "kind: Route" in route
    assert "name: wings-react-agent-sbx" in route
    assert "name: wings-react-agent-sbx" in route.split("to:")[1]

    profile = (WINGS_ROOT / "manifests" / "agent-profile-wings-react.yaml").read_text()
    assert "opendatahub.io/agent-profile: \"true\"" in profile
    assert "agent-profile-7c9e6679-7425-40de-944b-e07fc1f90ae7" in profile
    assert "profile.yaml:" in profile
    assert "kind: AgentProfile" in profile
    assert "displayName: WINGS ReAct Agent" in profile
    assert "llama-32-3b-instruct" in profile
    # Playground must call the agent Service (not the InferenceService) for MLflow agent traces.
    assert "langgraph-react-agent.my-first-model.svc.cluster.local:8080/v1" in profile
    assert "llama-32-3b-instruct-predictor.my-first-model.svc.cluster.local:8080/v1" not in profile

    secret = (WINGS_ROOT / "manifests" / "secret-wings-react-agent.example.yaml").read_text()
    assert "name: wings-react-agent" in secret
    assert "api-key: not-needed" in secret

    gitignore = (WINGS_ROOT / ".gitignore").read_text()
    assert ".cache/" in gitignore
    assert "secret-wings-react-agent.yaml" in gitignore

    install_help = _run(INSTALL, "--help")
    assert install_help.returncode == 0, install_help.stderr
    assert "minimal" in install_help.stdout.lower()

    ua = _run(WINGS_ROOT / "scripts" / "uninstall_react_agent.sh", "--help")
    assert ua.returncode == 0, ua.stderr
    assert "--operator" in ua.stdout.lower()


def test_check_help_documents_profile():
    result = _run(CHECK, "--help")
    assert result.returncode == 0, result.stderr
    text = result.stdout.lower()
    assert "--profile" in text


def test_check_demo_py_imports_and_evalhub_logic():
    sys.path.insert(0, str(WINGS_ROOT / "scripts"))
    from check_demo import (
        check_evalhub_instance,
        check_evalhub_pod,
        check_evaluations_nav,
        run_checks,
    )

    assert callable(run_checks)
    assert callable(check_evalhub_pod)
    assert callable(check_evalhub_instance)
    assert callable(check_evaluations_nav)


def test_evalhub_instance_manifest_and_install_wiring():
    manifest = (WINGS_ROOT / "manifests" / "evalhub-instance.yaml").read_text()
    lib = _library_text()
    check_py = (WINGS_ROOT / "scripts" / "check_demo.py").read_text()

    assert "kind: EvalHub" in manifest
    assert "database:" in manifest
    assert "type: sqlite" in manifest
    assert "lm-evaluation-harness" in manifest
    assert "tenancy: single" in manifest
    assert "/mlflow" in manifest
    assert "evalhub-instance.yaml" in lib
    assert "evalhub.trustyai.opendatahub.io/tenant-" in lib
    assert "check_evalhub_instance" in check_py
    assert "check_evaluations_nav" in check_py
    assert "check_evalhub_model_auth" in check_py
    assert "check_evalhub_endpoint_url" in check_py
    assert "check_evalhub_endpoint_url" in check_py
    assert "evalhub_cr_is_single_tenant" in check_py
    assert "disableLMEval" in lib
    assert "ensure_evalhub_model_auth_secret" in lib
    assert "ensure_maas_gateway_api_key_secret" in lib
    assert "wings-maas-gateway-api-key" in lib
    assert "resolve_evalhub_openai_base_url" in lib
    assert "maas-gateway." in lib


def test_evalhub_tenant_label_helper():
    sys.path.insert(0, str(WINGS_ROOT / "scripts"))
    from check_demo import namespace_has_evalhub_tenant_label

    assert namespace_has_evalhub_tenant_label(
        "kubernetes.io/metadata.name=my-first-model evalhub.trustyai.opendatahub.io/tenant="
    )
    assert not namespace_has_evalhub_tenant_label("kubernetes.io/metadata.name=my-first-model")


def test_judge_secret_helper():
    sys.path.insert(0, str(WINGS_ROOT / "scripts"))
    from check_demo import judge_api_key_populated

    assert judge_api_key_populated("dGVzdA==")
    assert not judge_api_key_populated("")
    assert not judge_api_key_populated("   ")


def test_servingruntime_version_current_logic():
    sys.path.insert(0, str(WINGS_ROOT / "scripts"))
    from check_demo import servingruntime_version_current

    assert servingruntime_version_current("v0.24.0", "v0.24.0")
    assert not servingruntime_version_current("v0.24.0", "v0.9.1.0")
    assert not servingruntime_version_current("v0.24.0", "")
    assert not servingruntime_version_current("", "v0.24.0")


def test_mlflow_workspace_proxy_wired_into_install_and_check():
    manifest = (WINGS_ROOT / "manifests" / "mlflow-workspace-proxy.yaml").read_text()
    lib = _library_text()
    check_py = (WINGS_ROOT / "scripts" / "check_demo.py").read_text()
    evalhub = (WINGS_ROOT / "manifests" / "evalhub-instance.yaml").read_text()

    assert "kind: Service" in manifest
    assert "name: wings-mlflow-ws-proxy" in manifest
    assert "X-MLflow-Workspace" in manifest
    # evalhub-instance.yaml routes MLFLOW_TRACKING_URI through this Service, so
    # install must create it and uninstall --all must remove it.
    assert "wings-mlflow-ws-proxy" in evalhub
    assert "mlflow-workspace-proxy.yaml" in lib
    assert "mlflow workspace proxy" in check_py
