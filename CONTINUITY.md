# WINGS continuity

## Snapshot
- 2026-12-28 [USER] RESUMED after new MachineSet node, supersedes pause. Implement 3.6 lifecycle and run two demo teardown/reinstall cycles without changing maxPods. Preserve unrelated work.
- 2026-12-28 [TOOL] 6phht, OCP 4.20.51 RHOAI 3.6.0. Both cycles passed. Two Ready nodes, each 250 pods and one GPU. No Pending pods. wings-demo running. my-first-model/llama-32-3b-instruct Stopped. 9 dashboards, 6 sources Available.
- 2026-12-28 [CODE] New CLI, three charts, upstream agent chart and two profiles, inventory in wings-system. Platform retained. No shared platform teardown or --all build eviction tested. No open questions. Local uncommitted changes.
- 2026-12-28 [TOOL] Latest EvalHub ARC Easy sample 4d5877c8-601b-4152-a149-819e79863eb5 completed. MLflow run f56ff53f0bf043f188ee3d61abf2a297 FINISHED. Final prepare passed. Demo ready in wings-demo.

## Decisions
- 2026-11-16 [USER] D001 ACTIVE: MaaS guide is URL/reviewed-commit reference only; no submodule or bundled clone.
- 2026-11-16 [USER] D002 ACTIVE: Maintain this ledger and start replies with a brief ledger snapshot.
- 2026-11-16 [CODE] D003 SUPERSEDED by D007: Keep installation entrypoints stable; new fixes live in small sourced shell modules.
- 2026-11-16 [USER] D004 HISTORICAL (standalone tools only): Default Garak target is the deployed local llama Service; notebook judge/MaaS target stays separately configured.
- 2026-11-16 [CODE] D005 ACTIVE: Six individual env[].valueFrom.secretKeyRef entries are the primary workbench credential path. Prior claim that RHOAI strips these was incorrect; Red Hat documents preservation during dashboard edits. envFrom is rebuilt. Legacy file mounts are optional compatibility only.
- 2026-11-17 [CODE] D006 ACTIVE: Evaluation prediction adapters propagate exceptions; never turn infrastructure failures into answer strings for scorers.

- 2026-12-28 [CODE] D007 ACTIVE: stable shell entrypoints, Python lifecycle modules, OLM + Helm and ownership inventory.

- 2026-12-28 [CODE] D008 ACTIVE: Default uninstall and reset remove demo releases, catalog, local credentials, recorded worker and PVCs. --all additionally removes build cache. Retain shared operators, gateway, foundation, MLflow history, namespaces and provisioned backup.
- 2026-12-28 [CODE] D009 ACTIVE: Presentation uses governed MaaS for agent, sandbox, OGX and workbench. Prepare seeds two-example ARC Easy and pauses backup. Manual model cleanup requires per-name selection.

## Done (recent)
- 2026-12-28 [TOOL] Full demo two cycles with real inference, invalid or missing key rejection on all five models, OGX discovery, two agent responses and persisted traces, notebook 01 calculator result 16 with one tool call and trace tr-8f87f615247c8702d056c5bc0c3c1899 with 15 spans.
- 2026-12-28 [TOOL] Successful repeat install --prepare after reset preserved all demo Helm revisions at 1 and reused evaluation ID. 143 offline tests and three Helm lints passed. Supersedes earlier partial tests.
- 2026-12-28 [TOOL] First teardown removed demo and catalog releases, PVCs, credentials. Initial ARC worker terminated during first image pull. Both subsequent ARC jobs completed. EvalHub uses direct MLflow HTTPS.
- 2026-12-28 [TOOL] KServe and dashboard operator granted namespaced Perses access. OpenTelemetry pods recreated after cert-manager RBAC. Router checks use a listener without SNI alongside public listener. DSC, DSCI and Monitoring Ready.

## Incidents
- 2026-12-28 [TOOL] I009 RESOLVED: EvalHub 3.6 wrote score runs FINISHED but left evaluation-card.json runs RUNNING. Verified exact IDs, metrics, and completed artifact status for both test jobs and closed only those two card runs. Prepare checks and reconciles this now.
- 2026-12-28 [TOOL] I007 RESOLVED: capacity and webhook, see Done. RHCL 1.5.3 migrated standalone Authorino subscription automatically. Keep RHCL shared.
- 2026-12-28 [TOOL] I008 RESOLVED: post-auth processing mode NONE on WINGS routes fixes HTTP 500. Both chat paths return 200. Dashboard operator reconciled after Perses, 9 dashboards served. EvalHub needs direct MLflow HTTPS.
- 2026-11-26 [TOOL] I006: Corrupt Perses project YAML (stray line 10) caused HTTP 500 for all dashboard and datasource reconciles. Preserved original at /perses/redhat-ods-monitoring.yaml.backup.z4uOlm on the Perses PVC, atomically repaired project, triggered reconciliation. Six sources Available. Tempo dashboard is served, but RHOAI restores its invalid panel reference in the CR, so its reconciliation remains Degraded.
- 2026-11-17 [TOOL] I005 RESOLVED: provider returned Key is blocked for prod agent/judges; old prod run 031369e971e34c31bc4582133c704eeb FINISHED despite failures because predict_fn returned error strings. User edited local YAMLs (not live Secrets); both local files contained the workshop key. Applied upstream value only; retained valid local MaaS key. Gateway inference/auth rejection and fresh evals now pass. Old eval has separate llama tool-call/recursion errors (4/8 ERROR); historical traces preserved. Direct-provider probe rejected by automatic approval review for sensitive egress; not executed or bypassed; configured gateway diagnostics sufficed.
- 2026-11-17 [TOOL] I004 DIAGNOSED (navigation): apparently empty workbench is an empty editor plus Git sidebar at the parent of the checkout. Evidence: Jupyter API lists wings and all four notebooks; clone init logs existing repo; original 20Gi PVC remains mounted. Mitigation: direct notebook tree link /notebook/my-first-model/wings-demo/lab/tree/wings/demo/notebooks/03_prod_eval_judges.ipynb; select file browser as needed. No file/storage mutations performed.
- 2026-11-16 [TOOL] I001 OPEN (upstream image): pip check reports appengine-python-standard 2.0.0 requires urllib3<2; kube-authkit 0.4.0 requires >=2.6.0. Reproduced with unchanged notebook image (urllib3 2.6.3, Click 8.1.8); not introduced by WINGS. Tested WINGS flows pass; cloud pipeline impact UNCONFIRMED. Mitigation: retain compatible cluster-auth packages; upstream image/package correction required.
- 2026-11-16 [TOOL] I002 OBSERVED: image SDK mlflow 3.10.1+rhaiv.3 logs AttributeError on flush_trace_async_logging in diagnostic code; trace was persisted/read successfully. Demo code does not call that method.
- 2026-11-16 [TOOL] I003 RESOLVED: populated judge Secret inaccessible after recreated Notebook lost custom volume. Mitigation: individual Secret env refs, supported by server and RHOAI docs; healthy key and actual notebook kernel verified. Notebook CRD prunes spec.template.metadata, so rollout revision uses pod-spec env instead.

## Working set
- 2026-12-28 [CODE] wings, lifecycle/, charts/, platform/operators/, profiles/, scripts/, tests/, README.md, docs/lifecycle.md, demo/notebooks/, walkthrough/, manifests/

## Receipts
- 2026-12-28 [TOOL] /tmp/wings-36-prepare.log exit 0. Final traces tr-31f074189ab59d9c33ba3d1e8978c851 and tr-a4d8ef812934aeafab52d123b7a1722b. Verified evaluation card and backup Stopped.
- 2026-12-28 [TOOL] /tmp/wings-36-reset-2.log and /tmp/wings-36-repeat.log exit 0. Job 4d5877c8-601b-4152-a149-819e79863eb5, score 0.5. Evaluation card 113e1a860a83450295938a31bef0ad1c. Notebook and agent traces read from MLflow.
- 2026-12-28 [TOOL] /tmp/wings-36-install-1.log exit 0, e1887413-0660-40f3-b7e5-58c1095d352c completed and persisted. /tmp/wings-36-pytest.log 143 passed.
- 2026-12-28 [TOOL] /tmp/wings-36-uninstall-1.log exit 0. First traces tr-52adc7e253b90fe96ad3fd18bb3ec449 and tr-152e231a7d6bb9122501a5f6d1697745. First reinstall /tmp/wings-36-install-1.log.
- 2026-12-28 [TOOL] Pre-migration source and cluster inventory /var/folders/bh/dgcm29s50rl1y7y9g1l1r0c80000gn/T/wings-35-q6ji3wzx. Helm lint all three charts passed. MaaS gateway Programmed, AuthPolicy Enforced, default tenant Ready. Llama Ready. Inventory active. No running tool sessions.
- 2026-11-26 [CODE] scripts/install.sh now verifies the Perses catalog from the dashboard pod before success. Live verifier returned ten, shell syntax passed, 26 cluster script tests passed.
- 2026-11-22 [TOOL] `./uninstall.sh --all` exit 0 on current cluster. Removed ReAct/OGX demo, 5 MaaS catalog sets + subscription/policy, MaaS DB, MLflow CR/PVC, EvalHub/proxy/RBAC, judge secret, observability stack/operator subscriptions, Agent Sandbox operator, InferenceService + ServingRuntime. `oc get` confirmed absent: IS, ServingRuntime, MLflow CR/PVC, Notebook/PVC, EvalHub, judge Secret, LLM endpoint ConfigMap. `bash -n scripts/uninstall.sh scripts/wings_lib.sh` passed.
- 2026-11-17 [TOOL] /tmp/wings-judged-notebook-recovery.log (91383 exit 0), /tmp/wings-notebook02-recovery.log (10764 exit 0). Persisted audit 70183: prod f979608abbf44df396f4bd4105fe41ad 8 OK / eval 00b28ad8a73d4c748f4601bb32b62bd2 4 OK, FINISHED, all metrics 1.0, no scorer errors. Notebook01 check 3977 passed; suite 50843: 127 passed; gateway verification 49742 passed; /tmp/wings-mlflow-recovery-health.log (17259 exit 0): 48/48.
- 2026-11-17 [TOOL] Trace audit 92154: prod 8/8 provider-auth ERROR; local inference 200. Catalog/config check 85657: authenticated catalog 200, ExternalModel Ready. New local-inference diagnostic run c971f14310a042a6a43008910c128852 / tr-60915d4947967cff83b47a2aaf30aaca persisted TraceStatus.OK.
- 2026-11-17 [TOOL] Prediction sync 62779 exit 0; original live files backed up under /opt/app-root/src/.wings-backups/mlflow-error-handling-20261117T140004Z. Tests 1810: 58 passed. Secret rotation check 72546: agent/judge keys set, same, sk-oai format; no values printed.
- 2026-11-17 [TOOL] Storage/UI inspection 3960, 44960, 30261 exit 0: wings-demo-0 2/2 Ready; PVC wings-demo Bound (pvc-553899c1-57d6-458f-a559-af7f53ddfed3). Jupyter root /opt/app-root/src; /api/contents/wings/demo/notebooks returns all four notebooks; workspace default left.current=git-sessions, main.widgets=[].
- 2026-11-16 [TOOL] /tmp/wings-new-cluster-install.log: full install session 28938, exit 0; all five MaaS end-to-end checks passed.
- 2026-11-16 [TOOL] /tmp/wings-new-cluster-check-after.log: 48/48, session 18324 exit 0.
- 2026-11-16 [TOOL] /tmp/wings-new-cluster-dependencies.log: corrected pip_install session 6126 exit 0; Click 8.1.8 / Hub 1.16.1.
- 2026-11-16 [TOOL] Pytest session 1426 exit 0: 103 passed.
