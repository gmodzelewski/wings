# Running WINGS on OpenShift AI 3.6

Start with the [quickstart](../README.md#quickstart). The CLI targets an existing OpenShift AI installation on OpenShift with a default storage class. It expects default-dsc, default-dsci and the standard redhat-ods namespaces. An oc login selects the cluster. Each command passes its namespace explicitly. The current oc project stays unchanged.

## Before a presentation

1. Run `./wings inspect` and check the API server, nodes, backup model, and inventory. Keep one active installer per cluster. The inventory stores a single demo project per cluster.
2. Run `./wings plan` offline to see the profile. Use `--profile minimal` to prepare just a workbench and MLflow. The minimal profile still uses the S3 storage service for artifacts.
3. Use `./install.sh --prepare` with the workshop credential available. Leave time for first image pulls, the binary agent build and the EvalHub worker. The cluster needs access to GitHub, Red Hat registries, GHCR, Python package indexes and the configured model provider.
4. Open **Observe & monitor → Dashboard**. The preflight for the presentation includes a request from the dashboard pod to Perses and requires the model dashboard.
5. Open **wings-demo** in Workbenches and MLflow. Run notebooks 01–03 in order. The deployed agent and its Sandbox both use the locally governed MaaS endpoint. The OGX endpoint discovers models at the gateway's shared /v1 endpoint. Agent services stay internal.
6. Run `./check.sh` after a change. It sends small chat prompts to all five models, checks access denial without a valid local key, calls both agents and verifies that two new traces with spans reached MLflow. These requests consume provider quota and add traces.

On 3.6.0 EvalHub writes an additional MLflow run for evaluation-card.json. It can leave the card run open after reporting success. Prepare checks the job ID, completed benchmark, stored metrics and downloaded card. Only after these checks does it close a still-running card entry for its own evaluation. Repeating prepare reuses the recorded job.

The provisioned Llama is a separate backup. `./wings backup start` waits for it to be Ready. `./wings backup stop` checks the Stopped condition and GPU capacity. Neither command changes the agent endpoint. Prepare pauses it after the evaluation. A plain installation leaves the model alone.

## Ownership and cleanup

| Layer | Source | Lifetime |
| --- | --- | --- |
| Provisioned cluster | OpenShift AI 3.6, cert-manager, GatewayClass and optional Llama in my-first-model | Provisioner |
| Shared platform | platform/operators, lifecycle/bootstrap.py, lifecycle/platform.py, wings-foundation | Retained for subsequent demos |
| Build cache | Pinned starter-kit source, ImageStream and BuildConfig | Retained until uninstall --all |
| Catalog | wings-catalog, local processing policy and Secrets | Demo |
| Presentation | wings-demo and upstream agent release | Demo |

The inventory ConfigMap in wings-system records the cluster ID, installation ID, project, object UIDs, changes to shared fields, release information, local key ID and evaluation ID. API keys and generated database passwords live in Secrets. Keep the inventory and restrict write access to administrators. A lost inventory requires inspection before cleanup. The CLI refuses to take over an existing Helm release or an unowned standalone object. Concurrent writes can fail on the ConfigMap resourceVersion.

Back up notebook edits first. Uninstall deletes the notebook PVC and OGX data. It removes the recorded evaluation worker, agent and demo releases, generated OGX storage, local key, catalog release and credentials. It leaves namespaces, operator installations, the MLflow workspace and monitoring history in place. The build cache can be dropped with `--all`. In particular, RHCL took over the provisioned Authorino operator on the reference cluster. Reversing that migration requires a cluster-specific recovery plan. The CLI never changes maxPods.

Use `./wings reset --prepare` for another presentation. For manually created models in the project use `./wings reset --select-models`. Review the type, namespace and name before typing the exact name. The optional selector covers InferenceService and LLMInferenceService. It leaves storage and unrelated runtimes alone.

## Extending the repository

Edit the YAML profiles together. WINGS_PROJECT and WINGS_MAAS_MODEL select a dedicated project and a catalog model. Set individual WINGS_SKIP_AGENT, WINGS_SKIP_OGX, WINGS_SKIP_MCP, WINGS_SKIP_OBSERVABILITY, WINGS_SKIP_EVALHUB or WINGS_SKIP_MAAS to 1 to disable features. The CLI rejects inconsistent profiles. Changing a live profile requires a demo teardown first.

Use a namespaced template in charts/wings-demo for a new optional demo that shares its lifetime. Add a feature in the profiles and validation, readiness in lifecycle/demo.py, and a functional check in lifecycle/smoke.py. Add an independent release for a different lifetime. Keep its credentials in Secrets, register it in the inventory and uninstall it before its prerequisites. Avoid shared resource adoption.

For GitOps, separate operator subscriptions, shared services, catalog, and workloads into ordered applications. Gate each dependency on actual health, including CSV success, CRDs, the relevant Ready conditions and a successful dashboard API request. Sync waves alone cannot establish that an operator has finished reconciling. This repository currently uses the local CLI as the single writer. Moving to Argo CD requires transferring ownership and replacing generated secrets, binary builds, key minting and smoke tests with explicit jobs or managed services.

## Diagnosing a deployment

- If scheduling reports Too many pods, inspect node allocatable pods and pending events. Add worker capacity through the provisioner.
- On the tested cluster the operator for Connectivity Link 1.5 managed Authorino. The installer waits for the control plane, Kuadrant, TLS, the MaaS AuthPolicy and the tenant before creating catalog resources. It does not install a second standalone Authorino.
- For OpenTelemetry admission failures, check whether the webhook started before the cert-manager role binding. The installer checks permission before recreating the affected operator pods one at a time.
- For missing Perses dashboards, inspect the dashboard operator's ObservabilityAvailable condition and the COO authorization roles in redhat-ods-monitoring. The dashboard operator creates its network policy after detecting Perses.
- A reencrypt Route uses a backend TLS check without SNI. The dedicated Gateway accepts those checks. Its allowed route namespaces are restricted.
- The 3.6.0 gateway on the reference cluster sent a buffered body to a post-auth processor expecting NONE. The WINGS EnvoyFilter adjusts only matching demo routes and preserves the pre-auth processor and authorization. Revalidate this workaround on upgrades.
- When the upstream credential changes, update the ignored input and reset the demo. This will also replace the 90-day local key. A repeat install preserves an existing workbench checkout. Save edits and reset to pick up a new snapshot.

Run `.venv/bin/python -m pytest -q` after installing pytest in the virtual environment. Lint all three charts with Helm. The older standalone helper scripts and example manifests are retained for existing walkthroughs. The lifecycle entrypoints no longer source wings_lib.sh.
