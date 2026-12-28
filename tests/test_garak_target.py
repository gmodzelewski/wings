"""Garak target, authentication and resubmission behavior."""

import json
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
LOCAL_URL = "http://llama-32-3b-instruct-predictor.my-first-model.svc.cluster.local:8080/v1"


def run_shell(script, job=None):
    environment = os.environ.copy()
    environment.pop("WINGS_LLM_MODEL", None)
    environment["TEST_JOB"] = json.dumps(job)
    return subprocess.run(
        ["bash", "-c", 'set -euo pipefail\nsource "$1/scripts/evalhub_submission.sh"\nsource "$1/scripts/garak_demo.sh"\n' + script, "test", str(ROOT)],
        capture_output=True, text=True, env=environment, timeout=10,
    )


def test_garak_ignores_maas_configmap_and_omits_implicit_auth():
    result = run_shell('''
resolved_provider=garak
PROJECT=my-first-model
MODEL_OVERRIDE=""
ENDPOINT_OVERRIDE=""
MODEL_AUTH_EXPLICIT=0
oc() { echo UNEXPECTED_CONFIGMAP_QUERY >&2; return 12; }
secret_has_api_key() { echo UNEXPECTED_SECRET_QUERY >&2; return 12; }
configure_evalhub_target
configure_evalhub_model_auth
printf '%s|%s|%s' "$LLM_MODEL" "$endpoint" "$model_auth_field"
''')
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"llama-32-3b-instruct|{LOCAL_URL}|"
    assert "UNEXPECTED" not in result.stderr


def test_garak_respects_explicit_model_endpoint_and_auth():
    result = run_shell('''
resolved_provider=garak
PROJECT=my-first-model
MODEL_OVERRIDE=custom-model
ENDPOINT_OVERRIDE=http://custom.my-first-model.svc.cluster.local:8080
MODEL_AUTH_EXPLICIT=1
MODEL_AUTH_SECRET=custom-auth
secret_has_api_key() { return 0; }
configure_evalhub_target
configure_evalhub_model_auth
printf '%s|%s|%s' "$LLM_MODEL" "$endpoint" "$model_auth_field"
''')
    assert result.returncode == 0, result.stderr
    assert "custom-model|http://custom.my-first-model.svc.cluster.local:8080/v1" in result.stdout
    assert '"secret_ref": "custom-auth"' in result.stdout


def test_lm_eval_keeps_configmap_target():
    result = run_shell('''
resolved_provider=lm
PROJECT=my-first-model
MODEL_OVERRIDE=""
ENDPOINT_OVERRIDE=""
oc() {
  case "$*" in
    *model_name*) echo qwen38-27b ;;
    *openai_base_url*) echo https://maas.example/v1 ;;
  esac
}
configure_evalhub_target
printf '%s|%s' "$LLM_MODEL" "$endpoint"
''')
    assert result.returncode == 0, result.stderr
    assert result.stdout == "qwen38-27b|https://maas.example/v1"


def test_lm_eval_explicit_target_does_not_require_configmap():
    result = run_shell('''
resolved_provider=lm
PROJECT=my-first-model
MODEL_OVERRIDE=explicit-model
ENDPOINT_OVERRIDE=http://explicit.example/v1
oc() { return 13; }
configure_evalhub_target
printf '%s|%s' "$LLM_MODEL" "$endpoint"
''')
    assert result.returncode == 0, result.stderr
    assert result.stdout == "explicit-model|http://explicit.example/v1"


@pytest.mark.parametrize("model,url,state,matches", [
    ("qwen38-27b", "https://maas.example/v1", "running", False),
    ("llama-32-3b-instruct", LOCAL_URL, "cancelled", False),
    ("llama-32-3b-instruct", LOCAL_URL, "failed", False),
    ("llama-32-3b-instruct", LOCAL_URL, "running", True),
    ("llama-32-3b-instruct", LOCAL_URL, "completed", True),
])
def test_demo_reuses_only_successful_or_active_matching_target(model, url, state, matches):
    job = {"items": [{"name": "demo", "resource": {"id": "test-id"},
                      "model": {"name": model, "url": url}, "status": {"state": state}}]}
    result = run_shell('''
evalhub_api_jobs_json() { printf '%s' "$TEST_JOB"; }
matching_demo_garak_job_id demo llama-32-3b-instruct "'''+LOCAL_URL+'"\n', job)
    assert (result.returncode == 0) == matches
    if matches:
        assert result.stdout.strip() == "test-id"
