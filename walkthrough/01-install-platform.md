# Module 1 — Install platform (MLflow + EvalHub + Garak)

**Time:** 8 minutes live (operators pre-enabled) | **Role:** Platform engineer  
**Where:** Laptop terminal (`oc get` only), standalone MLflow UI (`/mlflow`), RHOAI console (**Develop & train → Evaluations**)

## Live checks for 3.6

Run `./install.sh --prepare` before presenting. Select project and MLflow workspace **wings-demo**. The preinstalled Llama in my-first-model stays available as a stopped backup. See the [extension guide](../docs/lifecycle.md) for platform and demo dependencies.

```bash
./wings inspect
oc get dsc,dsci
oc get monitoring default-monitoring
oc get persesdashboard -n redhat-ods-monitoring
oc get maasmodelref,notebook,evalhub,ogxserver,sandbox -n wings-demo
helm list -n wings-demo
```

Open the completed ARC Easy sample in Evaluations, then the **wings-react-agent** experiment in MLflow.

## Historical 3.5 walkthrough

WINGS installs three platform layers on OpenShift AI:

| Layer | DSC component (typical) | What it gives you |
|-------|-------------------------|-------------------|
| **MLflow** | `mlflowoperator` (patch to `Managed` on 3.5 even if absent from stored spec) | Tracking server, traces, experiments, judges |
| **EvalHub** | `evalhuboperator` (3.4) or `trustyai` (3.5) + **EvalHub CR** in project | K8s orchestration for evaluation jobs; UI is **Develop & train → Evaluations** on 3.5 |
| **Garak** | `garakoperator` or EvalHub provider only (3.5) | Adversarial red-team scans via EvalHub |

Pre-stage with `./scripts/install.sh` (or `./install.sh` from repo root). On camera: **prove** each layer with `oc get` and the console — do not cold-install operators on stage.

| Term | What it is |
|------|------------|
| **Project** | OpenShift namespace `my-first-model` (dashboard) |
| **Workspace** | MLflow's name for that same project (`MLFLOW_WORKSPACE`) |
| **Experiment** | A named bucket inside the workspace (`wings-agent-tracing` vs `wings-agent-eval`) |
| **EvalHub job** | Platform evaluation run (lm-eval-harness, Garak, …) against a model endpoint |

**On stage:** pre-enable `Managed` and pre-apply manifests (see [00-presenter-setup.md](00-presenter-setup.md)). Live: `oc get` only for CRs and pods, then open `/mlflow` and EvalHub in the console.

### Where is MLflow in OpenShift AI 3.5?

Three surfaces. Live nav label is **Experiments** (Red Hat docs: **Experiments (MLflow)**).

| Surface | Path | What you get |
|---------|------|--------------|
| **Embedded dashboard** | Project → **Develop & train → Experiments** | Act 2 **Traces** (experiment → workflow **GenAI** → **Traces**). Act 3 run compare (**Model training** → Runs) |
| **Standalone MLflow app** | **Applications → Launch MLflow** or `https://<dashboard-host>/mlflow` | Datasets, Judges, full GenAI Evaluation (Acts 3–4) |
| **Workbench SDK** | `opendatahub.io/mlflow-instance=mlflow` on the Notebook | Logging from Jupyter — no in-notebook UI |

No extra toggle for the embedded view: `mlflowoperator: Managed` + `MLflow` CR named `mlflow`.

The old `OdhDashboardConfig.spec.dashboardConfig.mlflow` feature flag is **deprecated** (since 3.4) and has no effect.

If the pod is `Running` but **Applications** has no MLflow tile, open `mlflow_ui` from [partials/_attributes.md](partials/_attributes.md) and pick workspace **`my-first-model`**.

## Show

Values: [partials/_attributes.md](partials/_attributes.md).

### 1. Confirm MLflow operator (pre-staged)

```bash
oc get datasciencecluster default-dsc \
  -o jsonpath='{.spec.components.mlflowoperator.managementState}{"\n"}'
```

**Expected:** `Managed`

Off-camera enable if needed:

```bash
oc patch datasciencecluster default-dsc --type=merge \
  -p '{"spec":{"components":{"mlflowoperator":{"managementState":"Managed"}}}}'
```

```bash
oc get pods -n redhat-ods-applications | grep mlflow-operator
```

### 2. Confirm MLflow CR and server pod (pre-applied)

```bash
oc get mlflow -n redhat-ods-applications
oc get pods -n redhat-ods-applications -l app=mlflow
```

On camera: `oc get` only — do **not** `oc apply` the CR live.

### 3. Confirm EvalHub operator (pre-staged)

Confirm EvalHub operator state (on RHOAI 3.5 the component is `trustyai`):

```bash
# 3.4 example:
oc get datasciencecluster default-dsc \
  -o jsonpath='{.spec.components.evalhuboperator.managementState}{"\n"}'

# 3.5 example (EvalHub under TrustyAI):
oc get datasciencecluster default-dsc \
  -o jsonpath='{.spec.components.trustyai.managementState}{"\n"}'
```

Off-camera enable (`install.sh` does this automatically):

```bash
oc patch datasciencecluster default-dsc --type=merge \
  -p '{"spec":{"components":{"evalhuboperator":{"managementState":"Managed"}}}}'

# RHOAI 3.5 — if discover printed trustyai:
oc patch datasciencecluster default-dsc --type=merge \
  -p '{"spec":{"components":{"trustyai":{"managementState":"Managed"}}}}'
```

```bash
oc get pods -n redhat-ods-applications | grep -i eval-hub
```

**Expected:** `eval-hub-ui` pod `Running` in `redhat-ods-applications`. That alone is **not** enough for Act 5.

Confirm the **EvalHub instance** (`install.sh` applies `manifests/evalhub-instance.yaml`):

```bash
oc get evalhub evalhub -n my-first-model
oc get evalhub evalhub -n my-first-model -o jsonpath='{.spec.tenancy}{"\n"}'
oc get pods -n my-first-model -l app=eval-hub
```

**Expected:** EvalHub CR exists with `spec.tenancy: single`, phase `Ready`, `evalhub` server pod `Running` in `my-first-model`. Do **not** label the namespace `evalhub.trustyai.opendatahub.io/tenant` — that conflicts with single-tenant placement.

### 4. Confirm Garak pipeline / provider (pre-staged)

```bash
oc get pods -n redhat-ods-applications | grep -i garak
```

If a separate `garakoperator` DSC component exists, confirm it the same way as EvalHub. Garak appears as an **EvalHub provider** after the EvalHub CR is Ready — check the console:

**Develop & train → Evaluations** → project `my-first-model` → **Start evaluation run** → providers include **Garak** and **lm-eval-harness**.

### 5. Confirm demo project and endpoint ConfigMap (pre-staged)

```bash
oc get namespace my-first-model --show-labels | grep opendatahub.io/dashboard
oc get configmap wings-llm-endpoint -n my-first-model
```

**Expected endpoint** (in-cluster):

```text
http://llama-32-3b-instruct-predictor.my-first-model.svc.cluster.local:8080/v1
```

### 6. Confirm MLflow UI surfaces

**Embedded (Act 2 Traces):** project `my-first-model` → **Develop & train → Experiments** → `wings-agent-tracing` → workflow **GenAI** → **Traces**.

**Standalone (Acts 3–4, Datasets, Judges):** **Applications → Launch MLflow** → workspace **`my-first-model`**, or paste `mlflow_ui` from [partials/_attributes.md](partials/_attributes.md).

```bash
MLFLOW_UI='https://…/mlflow'
curl -skL -o /dev/null -w "%{http_code}\n" "${MLFLOW_UI}/health"
```

### 7. Confirm MaaS external judge model (pre-staged)

`install.sh` enables MaaS (`aigateway.modelsAsAService`), Gen AI Studio (Service Mesh 3 + OGX + MCP Catalog flags), registers five workshop models as RHOAI 3.5+ `ExternalProvider` + `ExternalModel` pairs (default notebook agent/judge: **qwen38-27b**), and patches judge Secret `wings-judge-llm` with the in-cluster gateway URL. MaaS judges do not require Playground. Both governance resources cover every selected catalog model. The installer validates inference and auth rejection from inside the workbench before reporting success. See [guide comparison](maas-guide-comparison.md).

```bash
oc get datasciencecluster default-dsc \
  -o jsonpath='{.spec.components.aigateway.modelsAsAService.managementState}{"\n"}'
oc get externalmodels.inference.opendatahub.io -n my-first-model
oc get maasmodelref -n my-first-model
```

**Console (RHOAI 3.5):** **Gen AI Studio → AI asset endpoints → Models** — **gpt-oss-120b** listed; **Gen AI Studio → API keys** — create a MaaS key for subscription `redhat-maas`.

### 8. Say the workspace rule

Workbench pods get `MLFLOW_TRACKING_URI` injected. You still set **`MLFLOW_WORKSPACE=my-first-model`**. EvalHub and Garak jobs target the ConfigMap endpoint above.

## Verification

- [ ] `mlflowoperator` is `Managed`; MLflow pod `Running`
- [ ] `modelsAsAService` is `Managed`; `externalmodel` / `maasmodelref` **gpt-oss-120b** Ready in `my-first-model`
- [ ] `ogx` is `Managed` with `OGXReady=True`; `ogxserver/wings-ogx` Ready in `my-first-model`
- [ ] **Gen AI Studio → Playground** nav visible; **Gen AI hub → MCP server** catalog visible
- [ ] **Gen AI Studio → AI asset endpoints** shows **gpt-oss-120b**; **API keys** page can mint a key
- [ ] EvalHub CR `evalhub` Ready in `my-first-model` (`./check.sh` → `evalhub instance`)
- [ ] **Develop & train → Evaluations** loads benchmarks for `my-first-model` (or screenshot fallback ready)
- [ ] Garak provider visible when starting an evaluation run (or screenshot fallback ready)
- [ ] `wings-llm-endpoint` ConfigMap present
- [ ] **Develop & train → Experiments** lists MLflow experiments for `my-first-model`
- [ ] Standalone `/mlflow` loads; workspace `my-first-model`

## Fallback screenshots

- `assets/screenshots/08-dashboard-verify.png` — MLflow home (this cluster)
- `demo/assets/placeholders/demo1-evalhub-submit.png` — EvalHub create job (Act 5)

## Learning outcomes

Enable MLflow, EvalHub, and Garak as RHOAI components; verify lab CRs; map the shared inference endpoint Acts 2–5 use.

## References

- [Install MLflow (RHOAI 3.4)](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.4/html/working_with_mlflow/installing-mlflow_mlflow)
- [Install MLflow (RHOAI 3.5)](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/working_with_mlflow/installing-mlflow_mlflow)
- [Track and compare MLflow experiments (RHOAI 3.5)](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/working_with_mlflow/track-and-compare-mlflow-experiments_mlflow) — embedded **Experiments** view (docs: Experiments (MLflow))
- Act 5 walkthrough: [05-evalhub-garak.md](05-evalhub-garak.md)

## Appendix — laptop rehearsal only

```bash
export MLFLOW_WORKSPACE=my-first-model
export MLFLOW_TRACKING_TOKEN=$(oc whoami --show-token)
export MLFLOW_TRACKING_URI=   # paste mlflow_ui from partials/_attributes.md
export MLFLOW_TRACKING_INSECURE_TLS=true
```
