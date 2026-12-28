#!/usr/bin/env bash
# Point Gen AI Studio Playground (lsd-genai-playground) at the Helm ReAct agent
# for model llama-32-3b-instruct so chat → LangGraph → MLflow experiment
# wings-react-agent.
#
# Playground does NOT call AgentProfile model.uri. It chats through OGX using
# llama-stack-config providers. Recreating the playground resets this patch —
# re-run this script after Create playground.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=wings_lib.sh
source "${ROOT}/scripts/wings_lib.sh"

PROJECT="${WINGS_PROJECT:-my-first-model}"
CM=llama-stack-config
PRED="http://${LLM_MODEL}-predictor.${PROJECT}.svc.cluster.local:8080/v1"
AGENT="http://${REACT_AGENT_NAME}.${PROJECT}.svc.cluster.local:8080/v1"

need_oc

if ! oc get ogxserver lsd-genai-playground -n "$PROJECT" >/dev/null 2>&1; then
  die "ogxserver/lsd-genai-playground not found in ${PROJECT}; create a Playground first"
fi
if ! oc get cm "$CM" -n "$PROJECT" >/dev/null 2>&1; then
  die "configmap/${CM} missing in ${PROJECT}"
fi

tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
oc get cm "$CM" -n "$PROJECT" -o jsonpath='{.data.config\.yaml}' >"$tmp"

if grep -qF "base_url: ${AGENT}" "$tmp"; then
  info "Playground already routes ${LLM_MODEL} via ${REACT_AGENT_NAME}"
else
  if ! grep -qF "base_url: ${PRED}" "$tmp"; then
    die "expected predictor base_url not found in ${CM} (playground config shape changed?)"
  fi
  # First predictor URL is vllm-inference-2 (namespace model).
  python3 - "$tmp" "$PRED" "$AGENT" <<'PY'
import sys
path, old, new = sys.argv[1], sys.argv[2], sys.argv[3]
text = open(path).read()
if text.count(old) < 1:
    raise SystemExit(f"predictor url not found: {old}")
open(path, "w").write(text.replace(old, new, 1))
PY
  oc create configmap "$CM" -n "$PROJECT" --from-file=config.yaml="$tmp" --dry-run=client -o yaml \
    | oc apply -f -
  oc label cm "$CM" -n "$PROJECT" \
    ogx.io/server=lsd-genai-playground ogx.io/watch=true opendatahub.io/dashboard=true --overwrite
  info "patched ${CM}: ${LLM_MODEL} → ${AGENT}"
fi

# Keep AgentProfile pointing at the agent Service (UI Load agent may overwrite).
run oc apply -f "${MANIFESTS}/agent-profile-wings-react.yaml"

# Reload playground pods so they pick up config.yaml
while read -r pod; do
  [[ -n "$pod" ]] || continue
  oc delete -n "$PROJECT" "$pod" --wait=false >/dev/null 2>&1 || true
done < <(oc get pods -n "$PROJECT" -o name 2>/dev/null | grep 'pod/lsd-genai-playground' || true)

info "Done. In Playground select model ${LLM_MODEL} (not a MaaS model), chat, then /mlflow → wings-react-agent"
