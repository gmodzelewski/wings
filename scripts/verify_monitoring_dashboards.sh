#!/usr/bin/env bash
set -euo pipefail

dashboard_namespace=${1:?dashboard namespace required}
monitoring_namespace=${2:?monitoring namespace required}
endpoint="http://data-science-perses.${monitoring_namespace}.svc:8080/api/v1/dashboards"
deadline=$((SECONDS + 300))

while true; do
  if oc exec --request-timeout=15s -n "$dashboard_namespace" deployment/rhods-dashboard -c rhods-dashboard -- \
    node -e '
      async function verify() {
        const [url, project] = process.argv.slice(1);
        const response = await fetch(url, {signal: AbortSignal.timeout(8000)});
        if (!response.ok) throw new Error("Perses HTTP " + response.status);
        const dashboards = (await response.json()).filter(d => d.metadata.project === project);
        if (!dashboards.some(d => d.metadata.name === "dashboard-1-model")) {
          throw new Error("Model dashboard missing from the Perses catalog in " + project);
        }
        console.log("Perses dashboards accessible from OpenShift AI:", dashboards.length);
      }
      verify().catch(error => { console.error(error.message); process.exitCode = 1; });
    ' "$endpoint" "$monitoring_namespace"; then
    exit 0
  fi
  if ((SECONDS >= deadline)); then
    oc get persesdashboard -n "$monitoring_namespace" \
      -o 'custom-columns=NAME:.metadata.name,AVAILABLE:.status.conditions[?(@.type=="Available")].status,MESSAGE:.status.conditions[?(@.type=="Available")].message' >&2
    exit 1
  fi
  sleep 10
done
