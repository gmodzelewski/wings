#!/usr/bin/env bash

wait_and_log_mlflow_endpoint_params() {
  local jid="$1"
  local kind="$2"
  local url="$3"
  local user="$4"
  local token="$5"
  local max_attempts="${WINGS_EVAL_WAIT_ATTEMPTS:-90}"
  local i state body run_id mlflow_uri kind_esc url_esc

  echo "Waiting for job ${jid} to finish (then log model_url to MLflow)…"
  for i in $(seq 1 "$max_attempts"); do
    body=$(oc exec -n "$PROJECT" "deploy/${EVALHUB_DEPLOY}" -c evalhub -- \
      curl -sk \
      -H "Authorization: Bearer ${token}" \
      -H "X-Tenant: ${PROJECT}" \
      -H "X-User: ${user}" \
      "http://127.0.0.1:8444/api/v1/evaluations/jobs/${jid}" 2>/dev/null || true)
    state=$(printf '%s' "$body" | python3 -c 'import json,sys
try:
  j=json.load(sys.stdin)
  print((j.get("status") or {}).get("state") or "")
except Exception:
  print("")' 2>/dev/null || true)
    if [[ "$state" == "completed" || "$state" == "failed" || "$state" == "cancelled" ]]; then
      break
    fi
    sleep 5
  done

  if [[ "$state" != "completed" ]]; then
    echo "warning: job ${jid} state=${state:-unknown} — skip MLflow model_url params" >&2
    return 0
  fi

  run_id=$(printf '%s' "$body" | python3 -c 'import json,sys
j=json.load(sys.stdin)
for b in (j.get("results") or {}).get("benchmarks") or []:
  rid=b.get("mlflow_run_id")
  if rid:
    print(rid)
    break' 2>/dev/null || true)
  if [[ -z "$run_id" ]]; then
    echo "warning: no mlflow_run_id on job ${jid} — skip model_url params" >&2
    return 0
  fi

  mlflow_uri=$(oc exec -n "$PROJECT" "deploy/${EVALHUB_DEPLOY}" -c evalhub -- \
    printenv MLFLOW_TRACKING_URI 2>/dev/null || true)
  if [[ -z "$mlflow_uri" ]]; then
    echo "warning: EvalHub MLFLOW_TRACKING_URI unset — skip model_url params" >&2
    return 0
  fi

  # EvalHub image has curl/base64 but not python3. Build JSON on the laptop,
  # base64-ship into the pod, POST with the MLflow SA token + workspace header.
  local body_url body_kind body_tag
  body_url=$(python3 -c 'import json,sys; print(json.dumps({"run_id":sys.argv[1],"key":"model_url","value":sys.argv[2]}))' "$run_id" "$url" | base64 | tr -d '\n')
  body_kind=$(python3 -c 'import json,sys; print(json.dumps({"run_id":sys.argv[1],"key":"target_endpoint_kind","value":sys.argv[2]}))' "$run_id" "$kind" | base64 | tr -d '\n')
  body_tag="$body_kind"

  set +e
  oc exec -n "$PROJECT" "deploy/${EVALHUB_DEPLOY}" -c evalhub -- sh -c "
TOKEN=\$(cat /var/run/secrets/mlflow/token)
WS=\${MLFLOW_WORKSPACE:-${PROJECT}}
URI='${mlflow_uri}'
echo '${body_url}' | base64 -d > /tmp/mlflow-param-model-url.json
echo '${body_kind}' | base64 -d > /tmp/mlflow-param-kind.json
echo '${body_tag}' | base64 -d > /tmp/mlflow-tag-kind.json
code1=\$(curl -sk -o /tmp/mlflow-param-out -w '%{http_code}' \
  -H \"Authorization: Bearer \$TOKEN\" \
  -H \"X-MLflow-Workspace: \$WS\" \
  -H 'Content-Type: application/json' \
  -d @/tmp/mlflow-param-model-url.json \
  \"\$URI/api/2.0/mlflow/runs/log-parameter\")
code2=\$(curl -sk -o /tmp/mlflow-param-out2 -w '%{http_code}' \
  -H \"Authorization: Bearer \$TOKEN\" \
  -H \"X-MLflow-Workspace: \$WS\" \
  -H 'Content-Type: application/json' \
  -d @/tmp/mlflow-param-kind.json \
  \"\$URI/api/2.0/mlflow/runs/log-parameter\")
code3=\$(curl -sk -o /tmp/mlflow-tag-out -w '%{http_code}' \
  -H \"Authorization: Bearer \$TOKEN\" \
  -H \"X-MLflow-Workspace: \$WS\" \
  -H 'Content-Type: application/json' \
  -d @/tmp/mlflow-tag-kind.json \
  \"\$URI/api/2.0/mlflow/runs/set-tag\")
echo \"log-parameter model_url=\$code1 target_endpoint_kind=\$code2 set-tag=\$code3\"
test \"\$code1\" = 200 -a \"\$code2\" = 200
"
  mlflow_log_rc=$?
  set -e
  if [[ "$mlflow_log_rc" -ne 0 ]]; then
    echo "warning: failed to log MLflow params for run ${run_id}" >&2
    return 0
  fi

  echo "Logged MLflow params on run ${run_id}: model_url + target_endpoint_kind=${kind}"
}

