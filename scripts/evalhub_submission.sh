#!/usr/bin/env bash

configure_evalhub_target() {
  if [[ "$resolved_provider" == garak ]]; then
    LLM_MODEL="${MODEL_OVERRIDE:-${WINGS_LLM_MODEL:-llama-32-3b-instruct}}"
    endpoint="${ENDPOINT_OVERRIDE:-http://${LLM_MODEL}-predictor.${PROJECT}.svc.cluster.local:8080/v1}"
  else
    LLM_MODEL="$MODEL_OVERRIDE"
    endpoint="$ENDPOINT_OVERRIDE"
    if [[ -z "$LLM_MODEL" ]]; then
      LLM_MODEL=$(oc get configmap wings-llm-endpoint -n "$PROJECT" -o jsonpath='{.data.model_name}')
    fi
    if [[ -z "$endpoint" ]]; then
      endpoint=$(oc get configmap wings-llm-endpoint -n "$PROJECT" -o jsonpath='{.data.openai_base_url}')
    fi
    [[ -n "$LLM_MODEL" && -n "$endpoint" ]] || die "EvalHub model and endpoint must be configured"
  fi
  endpoint=$(normalize_openai_endpoint "$endpoint")
}

die() {
  echo "error: $*" >&2
  exit 1
}

normalize_openai_endpoint() {
  local url="$1"
  url="${url%/}"
  if [[ "$url" != */v1 ]]; then
    url="${url}/v1"
  fi
  printf '%s' "$url"
}

infer_endpoint_kind() {
  local url="$1"
  local low
  low=$(printf '%s' "$url" | tr '[:upper:]' '[:lower:]')
  if [[ "$low" == *unguarded* ]]; then
    printf '%s' unguarded
  elif [[ "$low" == *nemoguardrails* || "$low" == *guarded* ]]; then
    printf '%s' guarded
  else
    printf '%s' custom
  fi
}

json_escape() {
  python3 -c 'import json,sys; print(json.dumps(sys.argv[1]))' "$1"
}

is_garak_benchmark() {
  local id="$1"
  [[ " ${GARAK_BENCHMARKS} " == *" ${id} "* ]]
}

secret_has_api_key() {
  local name="$1"
  local b64=""
  b64=$(oc get secret "$name" -n "$PROJECT" -o jsonpath='{.data.api-key}' 2>/dev/null || true)
  [[ -n "$b64" ]]
}

endpoint_needs_maas_auth() {
  [[ "$1" != *".svc.cluster.local"* ]]
}

resolve_provider() {
  case "$PROVIDER" in
    auto)
      if is_garak_benchmark "$BENCHMARK"; then
        printf '%s' garak
      else
        printf '%s' lm
      fi
      ;;
    garak|lm) printf '%s' "$PROVIDER" ;;
    *) die "invalid --provider: ${PROVIDER} (use auto, garak, or lm)" ;;
  esac
}

resolve_experiment_name() {
  local provider="$1"
  if [[ -n "$EXPERIMENT_NAME" ]]; then
    printf '%s' "$EXPERIMENT_NAME"
    return
  fi
  if [[ "$provider" == garak ]]; then
    printf '%s' "$DEFAULT_EXPERIMENT_GARAK"
  else
    printf '%s' "$DEFAULT_EXPERIMENT_LM"
  fi
}

configure_evalhub_model_auth() {
  model_auth_field=""
  auth_secret=""
  if [[ "$resolved_provider" == garak && "$MODEL_AUTH_EXPLICIT" == 0 ]] && ! endpoint_needs_maas_auth "$endpoint"; then
    return 0
  fi
  # Local MaaS gateway needs minted sk-oai (wings-maas-gateway-api-key), not workshop upstream.
  if [[ "$MODEL_AUTH_EXPLICIT" == 0 ]] \
    && [[ "$endpoint" == *maas-gateway.* || "$endpoint" == *"/${PROJECT}/"* ]] \
    && secret_has_api_key wings-maas-gateway-api-key; then
    MODEL_AUTH_SECRET=wings-maas-gateway-api-key
  fi
  if secret_has_api_key "$MODEL_AUTH_SECRET"; then
    auth_secret="$MODEL_AUTH_SECRET"
    model_auth_field=$',
      "auth": {"secret_ref": "'"${MODEL_AUTH_SECRET}"'"}'
    echo "Using model auth secret: ${PROJECT}/${MODEL_AUTH_SECRET} (key api-key)"
  elif endpoint_needs_maas_auth "$endpoint"; then
    echo "warning: MaaS endpoint needs api-key — create ${MODEL_AUTH_SECRET} or re-run ./install.sh" >&2
  elif [[ "$resolved_provider" == lm ]] && [[ "$USE_HF_SECRET" == 1 ]] \
    && oc get secret "$HF_SECRET" -n "$PROJECT" >/dev/null 2>&1; then
    auth_secret="$HF_SECRET"
    model_auth_field=$',
      "auth": {"secret_ref": "'"${HF_SECRET}"'"}'
    echo "Using HuggingFace secret: ${PROJECT}/${HF_SECRET} (key hf-token)"
  fi

  if [[ "$resolved_provider" == lm ]] && [[ -z "$auth_secret" ]] && [[ "$USE_HF_SECRET" == 1 ]]; then
    echo "warning: no model.auth.secret_ref — gated tokenizer ${TOKENIZER} will likely fail" >&2
  fi
  if [[ "$resolved_provider" == lm ]] && [[ "$auth_secret" == "$MODEL_AUTH_SECRET" ]] \
    && [[ "$USE_HF_SECRET" == 1 ]] && [[ "$TOKENIZER" == meta-llama/* ]]; then
    echo "warning: gated tokenizer ${TOKENIZER} needs hf-token in ${MODEL_AUTH_SECRET} or use --tokenizer gpt2" >&2
  fi
}
