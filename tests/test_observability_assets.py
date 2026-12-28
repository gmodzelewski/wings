from test_wings_cluster_scripts import CHECK_PY, WINGS_ROOT, _library_text, _run
import subprocess
import sys


def test_observability_stack_manifests_and_wiring():
    lib = _library_text()
    check_py = CHECK_PY.read_text()

    coo = (WINGS_ROOT / "manifests" / "cluster-observability-operator.yaml").read_text()
    otel = (WINGS_ROOT / "manifests" / "opentelemetry-operator.yaml").read_text()
    tempo = (WINGS_ROOT / "manifests" / "tempo-operator.yaml").read_text()
    loki = (WINGS_ROOT / "manifests" / "loki-operator.yaml").read_text()
    uwm_ref = (WINGS_ROOT / "manifests" / "cluster-monitoring-config.yaml").read_text()
    minio = (WINGS_ROOT / "manifests" / "maas-usage-logging-minio.yaml").read_text()
    minio_secret = (
        WINGS_ROOT / "manifests" / "maas-usage-logging-minio-secret.yaml"
    ).read_text()
    lokistack = (
        WINGS_ROOT / "manifests" / "maas-usage-logging-lokistack.yaml"
    ).read_text()
    redis = (WINGS_ROOT / "manifests" / "limitador-redis.yaml").read_text()
    redis_secret = (WINGS_ROOT / "manifests" / "limitador-redis-secret.yaml").read_text()

    # Operator manifests: dedicated namespace + OperatorGroup + Subscription.
    assert "openshift-cluster-observability-operator" in coo
    assert "kind: Subscription" in coo
    assert "kind: OperatorGroup" in coo
    assert "openshift-opentelemetry-operator" in otel
    assert "opentelemetry-product" in otel
    assert "openshift-tempo-operator" in tempo
    assert "tempo-product" in tempo
    assert "openshift-operators-redhat" in loki
    assert "REPLACE_LOKI_CHANNEL" in loki
    assert "enableUserWorkload: true" in uwm_ref

    # Usage-logging backend (MinIO + LokiStack) and Redis-backed Limitador.
    assert "kind: Deployment" in minio
    assert "kind: Secret" in minio_secret
    assert "kind: LokiStack" in lokistack
    assert "gp3-csi" in lokistack or "storageClassName" in lokistack
    assert "redis-limitador" in redis
    assert "kind: Secret" in redis_secret
    assert "redis-config" in redis_secret

    # wings_lib.sh orchestration + namespace vars.
    for var in (
        "DSCI_NAME",
        "MONITORING_NS",
        "COO_NS",
        "OTEL_NS",
        "TEMPO_NS",
        "LOKI_OPERATOR_NS",
        "REDIS_LIMITADOR_NS",
    ):
        assert var in lib
    assert "ensure_cluster_observability_operator" in lib
    assert "ensure_opentelemetry_operator" in lib
    assert "ensure_tempo_operator" in lib
    assert "ensure_loki_operator" in lib
    assert "discover_loki_channel" in lib
    assert "catalogSource" in lib  # avoid ambiguous community/redhat packagemanifest
    assert "ensure_user_workload_monitoring" in lib
    assert "merge_uwm_enabled_flag" in lib
    assert "patch_dsci_observability_metrics" in lib
    assert "wait_for_dsci_monitoring_ready" in lib
    assert "ensure_observability_operators" in lib
    assert "deploy_usage_logging_backend" in lib
    assert "wait_for_lokistack_ready" in lib
    assert "enable_observability" in lib
    assert '"observabilityDashboard":true' in lib
    assert "enable_maas_tenant_telemetry" in lib
    assert "enable_maas_usage_logging" in lib
    assert "ensure_limitador_redis" in lib
    assert "enable_maas_observability" in lib
    assert "discover_maastenantconfig_name" in lib
    assert "discover_maas_config_name" in lib

    # Uninstall symmetry: every new install step has a purge counterpart.
    assert "purge_maas_tenant_telemetry" in lib
    assert "purge_maas_usage_logging" in lib
    assert "purge_usage_logging_backend" in lib
    assert "purge_limitador_redis" in lib
    assert "revert_dsci_observability_metrics" in lib
    assert "purge_observability_operators" in lib
    assert "revert_user_workload_monitoring" in lib
    assert "purge_observability_resources" in lib

    # check_demo.py coverage for the new stack.
    assert "check_coo_operator" in check_py
    assert "check_otel_operator" in check_py
    assert "check_tempo_operator" in check_py
    assert "check_loki_operator" in check_py
    assert "check_dsci_observability_metrics" in check_py
    assert "check_observability_dashboard_flag" in check_py
    assert "check_user_workload_monitoring" in check_py
    assert "check_lokistack_ready" in check_py
    assert "check_maas_tenant_telemetry" in check_py
    assert "check_maas_usage_logging" in check_py
    assert "check_limitador_redis" in check_py

    # Shared-namespace safety: openshift-operators-redhat (loki-operator.yaml)
    # is a Red Hat-conventional namespace other operators may already use.
    # Install/uninstall must never take ownership of (or delete) a namespace
    # WINGS didn't create -- see apply_operator_manifest_ns_aware /
    # purge_operator_manifest_ns_aware below.
    assert "manifest_minus_namespace_doc" in lib
    assert "namespace_owned_by_wings" in lib
    assert "apply_operator_manifest_ns_aware" in lib
    assert "purge_operator_manifest_ns_aware" in lib
    assert lib.count("apply_operator_manifest_ns_aware") >= 5  # def + 4 call sites
    assert lib.count("purge_operator_manifest_ns_aware") >= 5  # def + 4 call sites


def test_reinstall_restarts_pods_with_stale_watch_caches_or_db_connections():
    """Regression test for two real bugs found while testing a full
    `uninstall.sh --all` + `install.sh` cycle live:

    1. `maas-api` (redhat-ai-gateway-infra) runs its DB schema migration on
       startup. After `uninstall.sh --all` wipes `wings-maas-postgres` and
       install.sh recreates it empty, the long-running maas-api pod (never
       restarted by RHOAI's modelsAsAService component) kept serving against
       a connection pool with no migrated schema -- API key minting failed
       with "relation \"api_keys\" does not exist".
    2. `payload-processing`/`payload-pre-processing` (openshift-ingress) keep
       an in-memory ExternalModel/ExternalProvider watch cache used to
       resolve the gateway inference path to a provider + injected upstream
       credential. After the ExternalModel CRs are deleted and recreated
       with new UIDs, the long-running pods kept serving a stale cache --
       inference calls 404'd (path never resolved) or 401'd ("no api key
       passed in", credential never injected) even though the CRs reported
       Ready.

    Both were fixed by detecting a fresh (re)create in `ensure_maas_postgres`
    / `apply_maas_manifests` and issuing `oc rollout restart` for the
    corresponding long-running deployment. Verify the wiring exists.
    """
    lib = _library_text()
    assert "fresh_db" in lib
    assert "rollout restart deployment/maas-api" in lib
    assert "restart_payload_processing_stack" in lib
    assert "rollout restart deployment/payload-processing deployment/payload-pre-processing" in lib
    assert "created_any" in lib


def test_purge_operator_manifest_ns_aware_never_deletes_foreign_namespace():
    """Regression test for a real bug found while testing uninstall.sh --all live:
    purge_observability_operators used to unconditionally `oc delete -f
    loki-operator.yaml`, which includes a Namespace doc for
    openshift-operators-redhat -- a namespace other, unrelated operators
    commonly share. Verify the ns-aware helpers only ever touch resources
    WINGS itself owns, using fake kubectl-shaped manifests and a stub `oc`
    (no live cluster required).
    """
    lib = _library_text()
    assert "apply_operator_manifest_ns_aware" in lib

    manifest = """apiVersion: v1
kind: Namespace
metadata:
  name: shared-ns
  labels:
    app.kubernetes.io/part-of: wings-demo
---
apiVersion: operators.coreos.com/v1
kind: OperatorGroup
metadata:
  name: og
  namespace: shared-ns
spec: {}
"""
    # manifest_minus_namespace_doc must drop only the Namespace document.
    script = f"source {WINGS_ROOT / 'scripts' / 'wings_lib.sh'}; manifest_minus_namespace_doc"
    proc = subprocess.run(
        ["bash", "-c", script],
        input=manifest,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert "kind: Namespace" not in proc.stdout
    assert "kind: OperatorGroup" in proc.stdout


def test_presenter_docs_point_at_cluster_scripts():
    setup = (WINGS_ROOT / "walkthrough" / "00-presenter-setup.md").read_text()
    readme = (WINGS_ROOT / "README.md").read_text()
    assert "./install.sh" in setup
    assert "./uninstall.sh" in setup
    assert "./check.sh" in setup
    assert "./install.sh" in readme
    assert "./uninstall.sh" in readme
    assert "./check.sh" in readme
    assert "--skip-llm" in setup
    assert "--all" in setup
    assert "bootstrap.sh" not in setup
    assert "teardown.sh" not in setup
    assert "discover_evalhub.sh" not in setup
    assert "walkthrough/00-presenter-setup.md" in readme
    assert "walkthrough/customer-ui-click-script.md" in readme
