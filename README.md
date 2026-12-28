# WINGS — Agent observability with MLflow on OpenShift AI

Demo assets for a 60-minute deep dive: trace a tool-using agent with MLflow on
OpenShift AI, evaluate a prompt change, gate it with a golden dataset + LLM
judges, then run platform benchmarks (EvalHub) and safety scans (Garak).

Public repo: https://github.com/gmodzelewski/wings

Two 60-minute paths run on the same cluster:

| Hour | On camera | Guide |
|------|-----------|-------|
| WINGS teaching | Notebooks + slides | [walkthrough/00-presenter-setup.md](walkthrough/00-presenter-setup.md) |
| Customer / partner | Pre-staged `/mlflow` UI only — no deck | [walkthrough/customer-ui-click-script.md](walkthrough/customer-ui-click-script.md) |

## Quickstart

Use a provisioned OpenShift AI 3.6.x cluster with cert-manager, the OpenShift AI inference GatewayClass, dynamic storage and enough capacity for the monitoring stack. Use a cluster administrator account. The presenter machine needs Bash, Python 3.12+, Git, Helm and oc. The live test used Helm 4.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-lifecycle.txt
./wings inspect
./wings plan
./install.sh --prepare
./check.sh
```

For the presentation profile, supply the workshop provider key through `WINGS_MAAS_UPSTREAM_API_KEY` or copy `manifests/secret-wings-maas-upstream-api-key.example.yaml` to `manifests/secret-wings-maas-upstream-api-key.yaml` and fill in `stringData.api-key`. Keep that file private. The installer mints a separate local MaaS key and stores credentials in Secrets.

Open **Develop & train → Workbenches** in project **wings-demo**, open the **wings-demo** workbench and select `wings/demo/notebooks`. Use the same project in MLflow and Evaluations. The demo sends inference requests through the cluster MaaS gateway to the workshop provider. Use demo data only.

| Command | Effect |
| --- | --- |
| `./wings plan --profile minimal` | Print the workbench and MLflow installation stages offline |
| `./install.sh` | Install the presentation profile, start its workbench and check real inference and tracing |
| `./install.sh --profile minimal` | Install MLflow and the workbench without a model provider |
| `./wings prepare` | Verify the demo, seed a short ARC Easy evaluation and pause the provisioned backup model |
| `./wings backup start` or `./wings backup stop` | Operate only the provisioned Llama in my-first-model |
| `./wings reset --prepare` | Delete demo resources including notebook storage, reuse platform and agent image, reinstall and prepare |
| `./wings reset --select-models` | Also offer a name confirmation for each live model in the demo project |
| `./uninstall.sh` | Delete demo workloads, PVCs, catalog, local credentials and the recorded evaluation job |
| `./uninstall.sh --all` | Also remove the local agent build configuration and image stream |

**Save workbench edits before reset or uninstall.** Cluster operators, shared platform services, MLflow history, namespaces and the provisioned backup model remain. The installer preserves an existing workbench checkout on repeated runs. Use `./check.sh` to exercise real model calls and create two fresh MLflow traces. The default profile requires the upstream provider to be reachable.

Read [Lifecycle and extension guide](docs/lifecycle.md) for the phase dependencies, ownership boundaries, recovery and migration from earlier versions.

## Layout

- `profiles/` selects demo features.
- `platform/operators/` contains OLM subscriptions and operator groups.
- `charts/` contains the storage, catalog and demo releases.
- `lifecycle/` runs readiness checks, manages ownership and coordinates Helm with OpenShift.
- `manifests/` contains platform inputs and historical standalone examples.
- `demo/`, `walkthrough/` and `slides/` contain the presentation material.
- `tests/` includes offline tests for lifecycle, demo code and presentation assets.

## Rebuild the slides

```bash
python3 slides/build_deck.py           # plain deck → slides/MLflow-on-RHOAI-Deep-Dive.pptx
python3 slides/revise_branded_deck.py  # branded deck → slides/AI Wings 3 - Deep Dive.pptx
```

Both `.pptx` outputs are gitignored — rebuild after cloning.
