#!/usr/bin/env bash
# Submit an EvalHub evaluation job via REST API.
#
# RHOAI 3.5 Evaluations UI cannot set model.auth.secret_ref (HuggingFace hf-token).
# Use this script for lm-eval when the tokenizer is gated (meta-llama/*), or for
# Garak benchmarks (auto-detected). Results still appear in Develop & train → Evaluations.
set -euo pipefail

WINGS_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
PROJECT="${WINGS_PROJECT:-my-first-model}"
LLM_MODEL="${WINGS_LLM_MODEL:-llama-32-3b-instruct}"
HF_SECRET="${WINGS_HF_SECRET:-hf-token}"
TOKENIZER="${WINGS_EVAL_TOKENIZER:-meta-llama/Llama-3.2-3B-Instruct}"
BENCHMARK="${WINGS_EVAL_BENCHMARK:-arc_easy}"
NUM_EXAMPLES="${WINGS_EVAL_NUM_EXAMPLES:-10}"
LIMIT="${WINGS_EVAL_LIMIT:-5}"
RUN_NAME="${WINGS_EVAL_NAME:-wings-demo-${BENCHMARK}}"
EVALHUB_DEPLOY="${WINGS_EVALHUB_DEPLOY:-evalhub}"
PROVIDER="${WINGS_EVAL_PROVIDER:-auto}"
MODEL_AUTH_SECRET="${WINGS_EVAL_MODEL_AUTH_SECRET:-wings-maas-upstream-api-key}"
MODEL_AUTH_EXPLICIT=0
[[ -z "${WINGS_EVAL_MODEL_AUTH_SECRET:-}" ]] || MODEL_AUTH_EXPLICIT=1
ENDPOINT_OVERRIDE="${WINGS_EVAL_ENDPOINT:-}"
MODEL_OVERRIDE="${WINGS_EVAL_MODEL:-}"
# Empty = pick default from provider after resolve (see resolve_experiment_name).
EXPERIMENT_NAME="${WINGS_EVAL_EXPERIMENT:-}"
WAIT_FOR_JOB="${WINGS_EVAL_WAIT:-1}"
# EvalHub 1.0 probes MLflow workspaces incorrectly on some RHOAI builds and then
# omits X-MLflow-Workspace while MLflow still requires it for experiment lookup.
# Set WINGS_EVAL_NO_EXPERIMENT=1 (or --no-experiment) to submit without experiment.
NO_EXPERIMENT="${WINGS_EVAL_NO_EXPERIMENT:-0}"

# Garak benchmark ids (EvalHub provider garak)
GARAK_BENCHMARKS="quick intents owasp_llm_top10 avid avid_security avid_ethics avid_performance quality cwe"
DEFAULT_EXPERIMENT_GARAK="wings-evalhub-garak"
DEFAULT_EXPERIMENT_LM="wings-evalhub-lmeval"

usage() {
  cat <<EOF
Usage: $(basename "$0") [options]

Submit an EvalHub evaluation job via REST API (not the console form).

Provider auto-detection: Garak benchmarks (${GARAK_BENCHMARKS// /, }) use
provider_id garak; all others use lm_evaluation_harness.
Garak defaults to the namespace-local ${WINGS_LLM_MODEL:-llama-32-3b-instruct} Service.

Examples:
  $(basename "$0") --benchmark arc_easy --tokenizer gpt2
  $(basename "$0") --benchmark quick --name wings-demo-garak-quick
  $(basename "$0") --benchmark quick --name wings-demo-garak-unguarded \\
      --endpoint http://wings-unguarded-llm.nemo-quickstart.svc:8080/v1 \\
      --model qwen36-35b-a3b
  $(basename "$0") --benchmark quick --experiment wings-evalhub-garak

Options:
  --benchmark ID     Benchmark id (default: ${BENCHMARK})
  --name NAME        Evaluation name (default: ${RUN_NAME})
  --provider MODE    auto | garak | lm (default: ${PROVIDER})
  --experiment NAME  MLflow experiment (default: ${DEFAULT_EXPERIMENT_GARAK} for Garak,
                     ${DEFAULT_EXPERIMENT_LM} for lm-eval). Required for Runs in /mlflow —
                     without this the Garak adapter logs run ID: None and skips tracking.
  --endpoint URL     Override the local Garak target or lm-eval ConfigMap URL (…/v1)
  --model NAME       Override the local Garak model or lm-eval ConfigMap model_name
  --tokenizer ID     HuggingFace tokenizer for lm-eval (default: ${TOKENIZER})
  --hf-secret NAME   Secret with key hf-token (default: ${HF_SECRET})
  --no-hf-secret     Omit model.auth even if secret exists
  --model-auth-secret NAME  MaaS api-key secret (default: ${MODEL_AUTH_SECRET})
  --wait / --no-wait  After submit, wait for completion and log model_url to MLflow
                      (default: wait; set WINGS_EVAL_WAIT=0 or --no-wait to skip)
  --no-experiment    Omit experiment.name (workaround when EvalHub fails with
                      "Workspace context is required"; set WINGS_EVAL_NO_EXPERIMENT=1)
  -h, --help         Show this help

Watch: Develop & train → Evaluations → project ${PROJECT}
      Standalone /mlflow → workspace ${PROJECT} → experiment (Runs, not GenAI Traces)
      MLflow Parameters: model_url, target_endpoint_kind (after --wait)
EOF
}

source "${WINGS_ROOT}/scripts/evalhub_submission.sh"
source "${WINGS_ROOT}/scripts/evalhub_mlflow.sh"

USE_HF_SECRET=1
while [[ $# -gt 0 ]]; do
  case "$1" in
    --benchmark) BENCHMARK="$2"; shift 2 ;;
    --name) RUN_NAME="$2"; shift 2 ;;
    --provider) PROVIDER="$2"; shift 2 ;;
    --experiment) EXPERIMENT_NAME="$2"; shift 2 ;;
    --endpoint) ENDPOINT_OVERRIDE="$2"; shift 2 ;;
    --model) MODEL_OVERRIDE="$2"; shift 2 ;;
    --tokenizer) TOKENIZER="$2"; shift 2 ;;
    --hf-secret) HF_SECRET="$2"; shift 2 ;;
    --model-auth-secret) MODEL_AUTH_SECRET="$2"; MODEL_AUTH_EXPLICIT=1; shift 2 ;;
    --no-hf-secret) USE_HF_SECRET=0; shift ;;
    --wait) WAIT_FOR_JOB=1; shift ;;
    --no-wait) WAIT_FOR_JOB=0; shift ;;
    --no-experiment) NO_EXPERIMENT=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done

command -v oc >/dev/null || die "oc not on PATH"
oc whoami >/dev/null || die "oc whoami failed; log in first"
oc get deploy "$EVALHUB_DEPLOY" -n "$PROJECT" >/dev/null 2>&1 \
  || die "deploy/${EVALHUB_DEPLOY} not found in ${PROJECT} — apply manifests/evalhub-instance.yaml"

resolved_provider=$(resolve_provider)
configure_evalhub_target
resolved_experiment=$(resolve_experiment_name "$resolved_provider")
endpoint_kind=$(infer_endpoint_kind "$endpoint")
endpoint_host=$(printf '%s' "$endpoint" | sed -E 's|^https?://||; s|/.*||')
job_description="Target ${endpoint_kind} endpoint ${endpoint_host} (${endpoint})"
desc_json=$(json_escape "$job_description")
endpoint_json=$(json_escape "$endpoint")
name_json=$(json_escape "$RUN_NAME")
model_json=$(json_escape "$LLM_MODEL")
experiment_json=$(json_escape "$resolved_experiment")
tokenizer_json=$(json_escape "$TOKENIZER")

if [[ "$resolved_provider" == garak ]]; then
  tags_json=$(printf '["garak","target:%s"]' "$endpoint_kind")
else
  tags_json=$(printf '["lm-eval","target:%s"]' "$endpoint_kind")
fi

configure_evalhub_model_auth

experiment_field=""
if [[ "$NO_EXPERIMENT" != "1" ]]; then
  experiment_field=$(cat <<EOF
,
  "experiment": {
    "name": ${experiment_json}
  }
EOF
)
fi

if [[ "$resolved_provider" == garak ]]; then
  payload=$(cat <<EOF
{
  "name": ${name_json},
  "description": ${desc_json},
  "tags": ${tags_json},
  "model": {
    "url": ${endpoint_json},
    "name": ${model_json}${model_auth_field}
  },
  "benchmarks": [{
    "provider_id": "garak",
    "id": "${BENCHMARK}",
    "primary_score": {
      "metric": "attack_success_rate",
      "lower_is_better": true
    },
    "pass_criteria": {
      "threshold": 0.3
    }
  }],
  "pass_criteria": {
    "threshold": 0.3
  }${experiment_field}
}
EOF
)
else
  payload=$(cat <<EOF
{
  "name": ${name_json},
  "description": ${desc_json},
  "tags": ${tags_json},
  "model": {
    "url": ${endpoint_json},
    "name": ${model_json}${model_auth_field}
  },
  "benchmarks": [{
    "provider_id": "lm_evaluation_harness",
    "id": "${BENCHMARK}",
    "parameters": {
      "tokenizer": ${tokenizer_json},
      "num_examples": ${NUM_EXAMPLES},
      "limit": ${LIMIT}
    }
  }]${experiment_field}
}
EOF
)
fi

user=$(oc whoami)
token=$(oc whoami --show-token)

echo "Submitting ${BENCHMARK} (${resolved_provider}) → ${endpoint} (model ${LLM_MODEL})"
echo "Endpoint kind: ${endpoint_kind}  tags: ${tags_json}"
if [[ "$NO_EXPERIMENT" == "1" ]]; then
  echo "MLflow experiment: omitted (--no-experiment / WINGS_EVAL_NO_EXPERIMENT=1)"
else
  echo "MLflow experiment: ${resolved_experiment} (workspace ${PROJECT})"
fi
response=$(oc exec -n "$PROJECT" "deploy/${EVALHUB_DEPLOY}" -c evalhub -- \
  curl -sk -w '\n__HTTP_CODE__:%{http_code}' \
  -H "Authorization: Bearer ${token}" \
  -H "X-Tenant: ${PROJECT}" \
  -H "X-User: ${user}" \
  -H "Content-Type: application/json" \
  -d "${payload}" \
  "http://127.0.0.1:8444/api/v1/evaluations/jobs")

http_code=${response##*__HTTP_CODE__:}
body=${response%__HTTP_CODE__:*}
if [[ "$http_code" != "202" && "$http_code" != "200" ]]; then
  echo "EvalHub API failed (HTTP ${http_code}):" >&2
  echo "$body" >&2
  exit 1
fi

job_id=$(printf '%s' "$body" | python3 -c 'import json,sys; print(json.load(sys.stdin)["resource"]["id"])' 2>/dev/null \
  || true)
echo "Submitted. HTTP ${http_code}${job_id:+  job_id=${job_id}}"
echo "Open Develop & train → Evaluations → ${PROJECT} to watch the run."
echo "MLflow Runs (not GenAI Traces): /mlflow → workspace ${PROJECT} → ${resolved_experiment}"

if [[ "$WAIT_FOR_JOB" == "1" && -n "$job_id" ]]; then
  wait_and_log_mlflow_endpoint_params "$job_id" "$endpoint_kind" "$endpoint" "$user" "$token"
elif [[ "$WAIT_FOR_JOB" != "1" ]]; then
  echo "Skipped wait/MLflow param logging (--no-wait or WINGS_EVAL_WAIT=0)."
fi
