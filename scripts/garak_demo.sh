#!/usr/bin/env bash

matching_demo_garak_job_id() {
  evalhub_api_jobs_json | python3 -c '
import json, sys
name, model, endpoint = sys.argv[1:]
for item in json.load(sys.stdin).get("items", []):
    target = item.get("model") or {}
    state = (item.get("status") or {}).get("state")
    if (item.get("name") == name and target.get("name") == model
            and target.get("url", "").rstrip("/") == endpoint.rstrip("/")
            and state not in {"failed", "cancelled"}):
        print(item["resource"]["id"])
        break
else:
    sys.exit(1)
' "$1" "$2" "$3"
}

submit_demo_garak_owasp_run() {
  # OWASP LLM Top 10 is EvalHub's Garak benchmark id "owasp_llm_top10".
  # Submitted with --no-wait so install.sh does not block on a long scan;
  # the job shows up as "Running" immediately and completes in the background.
  local job_name="${WINGS_GARAK_DEMO_NAME:-wings-demo-garak-owasp}"
  local endpoint="http://${LLM_MODEL}-predictor.${PROJECT}.svc.cluster.local:8080/v1"
  if [[ "${WINGS_SKIP_GARAK_DEMO:-0}" == 1 ]]; then
    log "skip demo Garak OWASP run (WINGS_SKIP_GARAK_DEMO=1)"
    return 0
  fi
  if ! oc get deploy evalhub -n "$PROJECT" >/dev/null 2>&1; then
    echo "warning: skip demo Garak OWASP run (deploy/evalhub missing in ${PROJECT})" >&2
    return 0
  fi
  if matching_demo_garak_job_id "$job_name" "$LLM_MODEL" "$endpoint" >/dev/null; then
    log "demo Garak OWASP run ${job_name} already submitted -- skip"
    return 0
  fi
  oc wait --for=condition=Ready "inferenceservice/${LLM_MODEL}" -n "$PROJECT" --timeout=900s
  log "submit demo Garak OWASP benchmark run (${job_name}) so Develop & train -> Evaluations has an entry"
  "${WINGS_ROOT}/scripts/submit_evalhub_eval_run.sh" \
    --benchmark owasp_llm_top10 --name "$job_name" \
    --endpoint "$endpoint" --model "$LLM_MODEL" --no-wait
}

