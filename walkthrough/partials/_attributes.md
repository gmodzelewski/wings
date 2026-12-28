# Cluster attributes (discovered from live cluster)

Sandbox URLs belong **only** here. Walkthrough modules paste `mlflow_ui` from this page — do not type `<gateway_host>` and do not hardcode a host in the modules. Update the table when you move clusters.

| Attribute | Value |
|-----------|-------|
| `gateway_host` | `rh-ai.apps.ocp.6phht.sandbox1049.opentlc.com` |
| `mlflow_ui` | `https://rh-ai.apps.ocp.6phht.sandbox1049.opentlc.com/mlflow` |
| `maas_gateway_host` | `maas-gateway.apps.ocp.6phht.sandbox1049.opentlc.com` |
| `dsc_name` | `default-dsc` |
| `rhoai_version` | `3.6.0` |
| `workbench_namespace` | `wings-demo` |
| `mlflow_namespace` | `redhat-ods-applications` |
| `mlflow_workspace` | `wings-demo` |
| `llm_namespace` | `wings-demo` |
| `llm_model` | `qwen38-27b` |
| `llm_base_url` | `https://maas-gateway.apps.ocp.6phht.sandbox1049.opentlc.com/wings-demo/qwen38-27b/v1` |
| `mlflow_experiment_tracing` | `wings-agent-tracing` |
| `mlflow_experiment_eval` | `wings-agent-eval` |
| `mlflow_experiment_eval_prod` | `wings-agent-eval-prod` |

## Today's cluster (copy-paste)

```bash
# Standalone MLflow UI (Act 2/3/Module 4 — Traces, Details & Timeline, Evaluation, Datasets)
# https://rh-ai.apps.ocp.6phht.sandbox1049.opentlc.com/mlflow

curl -sk -o /dev/null -w "%{http_code}\n" \
  https://rh-ai.apps.ocp.6phht.sandbox1049.opentlc.com/mlflow/health
```
