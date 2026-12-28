#!/usr/bin/env bash

pip_install() {
  local pod
  pod=$(workbench_pod)
  oc exec -i -n "$PROJECT" "$pod" -c "$WORKBENCH" -- python3 -m pip install \
    -q -r /dev/stdin --extra-index-url https://pypi.org/simple \
    < "${WINGS_ROOT}/demo/agent-tracing/requirements.txt"
}
