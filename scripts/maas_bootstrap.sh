#!/usr/bin/env bash

authorino_service_name() {
  oc get svc -n "$KUADRANT_NS" -o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{end}' \
    | grep -E '^authorino.*-authorization$'
}

wait_for_authorino_resources() {
  local timeout="${1:-180}" elapsed=0
  while ((elapsed < timeout)); do
    if oc get authorino -n "$KUADRANT_NS" -o name 2>/dev/null | grep -q . \
      && authorino_service_name >/dev/null 2>&1; then
      return 0
    fi
    sleep 3
    elapsed=$((elapsed + 3))
  done
  die "Authorino resource and authorization Service did not appear in ${KUADRANT_NS}"
}


ensure_authorino_tls() {
  local svc="" authorino_name=""
  if ! oc get namespace "$KUADRANT_NS" >/dev/null 2>&1; then
    return 1
  fi
  svc=$(authorino_service_name)
  authorino_name=$(oc get authorino -n "$KUADRANT_NS" -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)
  if [[ -z "$svc" || -z "$authorino_name" ]]; then
    return 1
  fi
  oc annotate service "$svc" -n "$KUADRANT_NS" \
    service.beta.openshift.io/serving-cert-secret-name=authorino-server-cert \
    --overwrite
  oc wait secret/authorino-server-cert -n "$KUADRANT_NS" --for=create --timeout=120s
  oc patch authorino "$authorino_name" -n "$KUADRANT_NS" --type=merge \
    -p '{"spec":{"listener":{"tls":{"enabled":true,"certSecretRef":{"name":"authorino-server-cert"}}}}}'
  oc -n "$KUADRANT_NS" set env deployment/authorino \
    SSL_CERT_FILE=/etc/ssl/certs/openshift-service-ca/service-ca-bundle.crt \
    REQUESTS_CA_BUNDLE=/etc/ssl/certs/openshift-service-ca/service-ca-bundle.crt
  oc rollout status deployment/authorino -n "$KUADRANT_NS" --timeout=180s
  if oc get gateway maas-default-gateway -n "$GATEWAY_NS" >/dev/null 2>&1; then
    oc annotate gateway maas-default-gateway -n "$GATEWAY_NS" \
      security.opendatahub.io/authorino-tls-bootstrap=true --overwrite
  fi
}


enable_maas() {
  if [[ "${WINGS_SKIP_MAAS:-0}" == 1 ]]; then
    log "skip MaaS (WINGS_SKIP_MAAS=1)"
    return 0
  fi
  info "enabling MaaS external model ${MAAS_MODEL} for judges"
  case " $MAAS_CATALOG_MODELS " in
    *" $MAAS_MODEL "*) ;;
    *) die "WINGS_MAAS_MODEL must be included in WINGS_MAAS_CATALOG_MODELS" ;;
  esac
  enable_maas_operator
  ensure_kuadrant
  wait_for_authorino_resources
  ensure_authorino_tls
  wait_for_kuadrant_ready 600
  ensure_maas_postgres
  if ! wait_for_maas_crds 120; then
    wait_for_maas_crds 600
  fi
  ensure_maas_gateway
  wait_for_maas_namespace 120
  ensure_authorino_tls
  oc wait gateway/maas-default-gateway -n "$GATEWAY_NS" --for=condition=Programmed --timeout=180s
  oc wait secret/maas-default-gateway-service-tls -n "$GATEWAY_NS" --for=create --timeout=120s
  patch_maas_gateway_tls
  ensure_maas_gateway_route
  oc wait deployment/maas-api -n redhat-ai-gateway-infra --for=create --timeout=300s
  oc rollout status deployment/maas-api -n redhat-ai-gateway-infra --timeout=180s
  wait_for_pod_grep "$MLFLOW_NS" "maas-controller" 120 0 || true
  bootstrap_maas_upstream_secret
  apply_maas_manifests
  reconcile_maas_subscription
  wait_for_maas_modelref_ready 600
  ensure_genai_dashboard_prereqs || true
  enable_maas_observability || true
  local host="" base_url="" maas_key=""
  host=$(discover_maas_gateway_host)
  base_url=$(discover_maas_judge_base_url)
  if [[ -z "$base_url" ]]; then
    die "could not discover MaaS judge base URL"
  fi
  maas_key="${WINGS_JUDGE_API_KEY:-}"
  if [[ -z "$maas_key" ]]; then
    maas_key=$(read_secret_key wings-judge-llm "$PROJECT" JUDGE_API_KEY)
  fi
  # Reuse a working key on reruns; do not accumulate a new 90-day key each time.
  if [[ "$maas_key" != sk-oai-* ]] || ! maas_inference_probe "$base_url" "$maas_key"; then
    maas_key=$(mint_maas_api_key "$host")
  fi
  if [[ -z "$maas_key" ]]; then
    die "no valid MaaS API key for judges"
  fi
  patch_judge_secret_for_maas "$base_url" "$maas_key"
  ensure_maas_gateway_api_key_secret
  sync_llm_endpoint_configmap
  info "MaaS judge endpoint: ${base_url}"
}

