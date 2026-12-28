# MaaS installation reference and validation

WINGS uses the [RHOAI MaaS companion guide](https://github.com/rh-aiservices-bu/rhoai-maas-guide)
as its MaaS reference. The guide identifies itself as a companion to the Red Hat
product documentation, rather than a replacement for it. This comparison reviewed
commit [`fa34c69540df5c9aa16352ff974679d59515fc36`](https://github.com/rh-aiservices-bu/rhoai-maas-guide/tree/fa34c69540df5c9aa16352ff974679d59515fc36).
The guide is a reference, not an installation dependency.

WINGS targets RHOAI **3.5+**. The live validation cluster runs **3.5.2**, with
Connectivity Link **1.4.4**. The guide also covers 3.4; its legacy ExternalModel
API is not the API used by the corrected WINGS installer.

## Phase comparison

| Guide phase | WINGS implementation and differences |
|---|---|
| 1: Operators | Uses existing RHOAI; installs Connectivity Link when absent. MaaS uses Kuadrant/Authorino and Limitador. WINGS also installs operators needed by the rest of the demo. |
| 2: Gateway and authorization | Bootstraps Authorino TLS before waiting for readiness. Requires the MaaS gateway to be Programmed. Retains the existing RHOAI-managed GatewayClass; uses a ClusterIP Service and an OpenShift reencrypt Route rather than requiring a dedicated load balancer. The HTTPS listener has no public-hostname filter because the router uses internal SNI. |
| 3: Database | Demo PostgreSQL is called `wings-maas-postgres`. Supplies DB configuration in the application and AI gateway namespaces. Restarts maas-api when recreating an empty DB so schema migration runs. This is a lab database, not an HA deployment. |
| 4: RHOAI | Enables `aigateway.modelsAsAService`; preserves other DSC components and enables dashboard navigation. Does not replace the whole cluster configuration with the guide's sample DSC. |
| 5: Models and governance | Uses hosted workshop models. Each is an `inference.opendatahub.io` ExternalProvider plus ExternalModel, published through a `maas.opendatahub.io` MaaSModelRef. Both governance lists are generated from the chosen catalog. Default catalog has five models; default notebook model is `qwen38-27b`. |
| 6: Verification | Requires an inference probe before saving judge configuration. The final installation check runs inside the workbench using its Secret-injected environment: catalog listing, inference for each model, and rejection of missing/invalid keys. |
| 7: Observability | Installs monitoring operators, usage logging and Redis-backed Limitador. WINGS additionally enables UWM; the guide explains it is optional for RHOAI 3.5's native monitoring stack. |
| 8: External providers | Provider Secret has the required `inference.llm-d.ai/ipp-managed=true` label. Providers hold the upstream credential; notebook/EvalHub clients use a local MaaS key. Model translation explicitly sets the upstream target, OpenAI chat format, and `/v1/chat/completions` path. |
| 9: External OIDC | Not enabled: WINGS uses OpenShift identity and the `system:authenticated` demo subscription. Keycloak is an optional feature in the guide. |

## Corrections

- Replaced legacy ExternalModel/`credentialRef` manifests with 3.5 provider/model
  pairs. On upgrades, the installer removes WINGS-owned legacy parents with
  `--cascade=orphan`, preserving their generated provider/model children.
- Added `qwen38-27b` to subscription coverage. Before this correction its backend
  was healthy, but MaaS reported `Pending/NoPairingFound`: the auth policy covered
  the model while the subscription did not. Catalog overrides now generate both
  governance lists together through `scripts/render_maas_governance.py`.
- Required MaaS failures stop installation. Previously many failures were ignored
  and an upstream fallback could hide a broken gateway. There is no automatic
  direct-provider fallback in the notebook loader or EvalHub endpoint selection.
- Reuse a working MaaS key on reruns. New keys must be minted through the gateway
  and Authorino; the port-forward helper is diagnostic only.
- Set the OpenShift Route timeout to 300 seconds, matching model HTTPRoute request
  timeouts. A workbench inference check exposed HTTP 504 with the shorter router
  default even though model listing and the CPU simulator passed.
- Keep the upstream provider Secret out of the workbench. Only the MaaS client
  config is injected through individual `secretKeyRef` entries. The environment
  loader reports missing configuration; creating a Secret alone does not inject it.
- Corrected the notebook error text: check the Secret references and populated Secret before
  suggesting key creation. Reapplying an empty example is not a repair.

The notebook agent and judges have separately named configuration keys, but
`install.sh` currently sets both to the selected MaaS model. The separate
LangGraph ReAct service retains its in-cluster llama configuration. These are
different paths; the notebook's defaults should not be described as a 3B/120B
split after running the installer.

## Running and checking

On fresh clusters, Kuadrant's CRD can exist before its Authorino resource and
authorization Service appear. WINGS waits for both, then waits for the serving
certificate before enabling TLS. It creates the MaaS gateway before waiting for
tenant provisioning, and waits for the gateway certificate and maas-api Deployment
before validating them. This ordering lives in `scripts/maas_bootstrap.sh` and
prevents the early exit observed on a fresh RHOAI 3.5.3 cluster on 2026-11-16.

```bash
./install.sh
./check.sh
```

The final installer check executes `scripts/verify_workbench_maas.py` inside
`wings-demo`. It prints pass/fail status without displaying keys or provider
responses. Workbench changes can restart its pod; restart the notebook kernel
and rerun its environment cell after installation.

For the guide's broader CPU simulator/rate-limit verification on WINGS, adapt
`manifests/06-verification/verify.sh` in a temporary copy as follows:

- Set `MODEL_NS=my-first-model`, which the WINGS gateway allows.
- Change the PostgreSQL deployment health check from `postgres` to
  `wings-maas-postgres`.
- Set `MAAS_HOSTNAME` to the host of Route
  `openshift-ingress/maas-default-gateway`.

Use a separate checkout of the reviewed guide commit. Its verifier creates and cleans up its own
simulator, subscription, auth policy, model reference and API key. During this
comparison it passed **15 checks**, including successful simulator inference,
HTTP 401 for missing/invalid keys, and HTTP 429 under the test subscription's
rate limit. The temporary resources were removed.

### Validation result (2026-11-12)

| Check | Result |
|---|---|
| Full `./install.sh` rerun after fixes | Exit 0, `install complete`; ReAct build and deployment also completed |
| Workbench inference | HTTP 200 with completion choices for all five catalog models |
| Workbench auth enforcement | Missing and invalid keys rejected for every catalog model |
| Notebook environment loader | `JUDGE_API_KEY=set`, `JUDGE_MODEL=qwen38-27b`, local gateway URL |
| Workbench credentials | MaaS client Secret mounted; upstream provider Secret absent |
| Guide simulator verifier (adaptations above) | 15 passed, 0 failed; test resources cleaned up |
| `./check.sh` | 48/48 passed |
| Local `.venv/bin/python -m pytest -q` | 98 passed |

These checks validate the existing cluster and its hosted providers. They do not
constitute a destructive uninstall/reinstall test or a complete run of every
MLflow evaluation notebook. Source changes remain local until committed and
published; the cluster configuration changes have already been applied.

The workbench pip step also reported an Elyra dependency conflict:
`odh-elyra 5.0.0` requires `click==8.1.8`, while the environment has `8.5.1`.
MaaS validation passed despite this; Elyra pipeline workflows were not validated
or changed as part of the MaaS correction.

### Fresh-cluster follow-up (2026-11-16)

The new OpenShift 4.20.46 / RHOAI 3.5.3 cluster initially passed only 25/48
health checks. The fresh-bootstrap ordering correction described above allowed
the installer to finish the missing MaaS, Playground, MCP, EvalHub and agent
deployments. The stale llama ServingRuntime was refreshed from the cluster's
v0.24.0 template.

The earlier Click conflict is now fixed. Notebook requirements constrain Click
to 8.1.8 and Hugging Face Hub below 1.17, which is compatible with the notebook
image's Elyra 5.0.0. Review these constraints together when changing the notebook
image. `scripts/workbench_dependencies.sh` installs requirements from the local
checkout, so an older workbench clone cannot silently choose a different set.
The current workbench requirements file was also updated for notebook pip cells.

Validation completed:

- Full installer exited successfully; health checks passed 48/48.
- All five MaaS models served inference and rejected absent/invalid keys.
- Local llama returned 4 for an arithmetic probe.
- Helm ReAct agent and AI Hub Sandbox served correct responses; an agent trace
  was read back from MLflow.
- Workbench MLflow run/trace writes and reads succeeded.
- Notebook imports and an MLflow Correctness judge passed after dependency repair.
- Local test suite passed 103 tests.
- The asynchronous Garak OWASP scan was actively processing probes; completion
  of the full safety scan is separate from installation readiness.

One image-level package conflict remains: App Engine requires `urllib3<2`, while
`kube-authkit 0.4.0` requires `urllib3>=2.6.0`. A temporary pod running the unchanged
notebook image reproduced the same `pip check` failure, before any WINGS packages
were installed into that pod. The diagnostic pod was deleted. The tested WINGS
flows pass; resolving this constraint conflict requires a compatible upstream
notebook image/package combination. Its effect on App Engine/Elyra cloud pipeline
features was not tested.

### Durable workbench Secret injection (2026-11-16)

A later dashboard update recreated wings-demo without the custom judge volume.
The Secret remained populated, but notebook 03 reported JUDGE_API_KEY=MISSING.
The earlier assumption that RHOAI strips individual secretKeyRef entries was wrong.

The manifest now uses six individual Secret references in the container env list.
This follows the [RHOAI workbench documentation](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/working_on_projects/using-project-workbenches_projects),
which distinguishes preserved individual references from rebuilt envFrom arrays.
The old judge file mount is no longer required. The loader still understands a
legacy mount, while the installer verifier checks the actual injected environment.

`scripts/configure_workbench_llm.py` preserves other Notebook settings, installs
those references, and updates a nonsecret pod-spec revision when Secret values
change. It waits for the matching pod to be Ready. This runs after MaaS configures
the Secret, so the initial empty example cannot remain cached in the workbench.
Secret rotation through other tools requires restarting the workbench.
