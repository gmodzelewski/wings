from test_wings_cluster_scripts import CHECK_PY, WINGS_ROOT, _library_text, _run
import subprocess
import sys


def test_maas_external_model_manifests():
    external = (WINGS_ROOT / "manifests" / "maas-external-model-gpt-oss-120b.yaml").read_text()
    modelref = (WINGS_ROOT / "manifests" / "maas-modelref-gpt-oss-120b.yaml").read_text()
    auth_sub = (WINGS_ROOT / "manifests" / "maas-auth-subscription-redhat-maas.yaml").read_text()
    lib = _library_text()
    check_py = CHECK_PY.read_text()
    assert "kind: ExternalModel" in external
    assert "maas-rhdp.apps.maas.redhatworkshops.io" in external
    assert "targetModel: gpt-oss-120b" in external
    assert "kind: ExternalProvider" in external
    assert "apiVersion: inference.opendatahub.io/v1alpha1" in external
    assert "externalProviderRefs:" in external
    assert "wings-maas-upstream-api-key" in external
    assert "opendatahub.io/genai-asset" in external
    assert "opendatahub.io/dashboard" in external
    assert "label_maas_external_model_assets" in lib
    assert "externalproviders.inference.opendatahub.io" in lib
    # gen-ai-aa-custom-model-endpoints was an earlier workaround ConfigMap that
    # duplicated these models in Gen AI Studio -> AI asset endpoints with a
    # "(workshop)" suffix stuck in "Unknown" status (it referenced a secret,
    # endpoint-api-key-1, that was never created). Native CR labelling via
    # label_maas_external_model_assets now covers this -- the manifest file is
    # gone and install.sh actively deletes the ConfigMap on clusters that still
    # have it from an earlier run.
    assert not (WINGS_ROOT / "manifests" / "gen-ai-aa-custom-model-endpoints.yaml").exists()
    assert "delete configmap gen-ai-aa-custom-model-endpoints" in lib
    assert "kind: MaaSModelRef" in modelref
    assert "kind: ExternalModel" in modelref
    assert "kind: MaaSSubscription" in auth_sub
    assert "kind: MaaSAuthPolicy" in auth_sub
    assert "redhat-maas" in auth_sub
    assert "gpt-oss-20b" in auth_sub
    assert "llama-scout-17b" in auth_sub
    assert "qwen36-35b-a3b" in auth_sub
    for model in ("gpt-oss-120b", "gpt-oss-20b", "llama-scout-17b", "qwen36-35b-a3b", "qwen38-27b"):
        em = (WINGS_ROOT / "manifests" / f"maas-external-model-{model}.yaml").read_text()
        mr = (WINGS_ROOT / "manifests" / f"maas-modelref-{model}.yaml").read_text()
        assert f"name: {model}" in em
        assert f"targetModel: {model}" in em
        assert "secretRef:" in em
        assert "externalProviderRefs:" in em
        assert "name: wings-maas-upstream-api-key" in em
        assert f"name: {model}" in mr
    assert "MAAS_CATALOG_MODELS" in lib
    assert "maas-external-model-${model}.yaml" in lib or 'maas-external-model-${model}.yaml' in lib
    assert "inference.llm-d.ai/ipp-managed" in lib
    upstream_example = (
        WINGS_ROOT / "manifests" / "secret-wings-maas-upstream-api-key.example.yaml"
    ).read_text()
    assert "inference.llm-d.ai/ipp-managed" in upstream_example
    assert "inference.networking.k8s.io/bbr-managed" in upstream_example
    assert "WINGS_MAAS_CATALOG_MODELS" in check_py
    assert "gpt-oss-20b" in check_py
    assert "llama-scout-17b" in check_py
    assert "qwen36-35b-a3b" in check_py
    assert "qwen36-35b-a3b" in lib
    assert "check_maas_external_model" in check_py
    assert "check_maas_modelref" in check_py
    kuadrant = (WINGS_ROOT / "manifests" / "kuadrant-dev.yaml").read_text()
    gateway = (WINGS_ROOT / "manifests" / "maas-default-gateway.yaml").read_text()
    gw_cfg = (WINGS_ROOT / "manifests" / "maas-default-gateway-config.yaml").read_text()
    assert "kind: Kuadrant" in kuadrant
    assert "redhat-ai-gateway-infra" in gateway
    assert "maas-default-gateway-config" in gateway
    assert "parametersRef" in gateway
    assert "type: ClusterIP" in gw_cfg
    assert "maas-default-gateway-config.yaml" in lib
    assert "maas-default-gateway-route.yaml" in lib
    assert "ensure_maas_gateway_route" in lib
    assert "LoadBalancer address pending" in lib
    gw_route = (WINGS_ROOT / "manifests" / "maas-default-gateway-route.yaml").read_text()
    assert "kind: Route" in gw_route
    assert "maas-default-gateway" in gw_route
    assert "reencrypt" in gw_route
    assert "enable_maas()" in lib
    assert "enable_genai_studio" in lib
    assert "enable_ogx_dsc" in lib
    assert "deploy_ogx_server" in lib
    assert "enable_mcplifecycle" in lib
    assert "ensure_servicemesh" in lib
    assert "ensure_genai_dashboard_prereqs" in lib
    assert "ensure_maas_dashboard_prereqs" not in lib
    assert '"guardrails":true' in lib
    assert "guardrails" in lib
    assert '"agentsCatalog":true' in lib
    assert '"agentOps":true' in lib
    assert '"agentConfigManagement":true' in lib
    assert '"aiAssetCustomEndpoints":true' in lib
    assert '"externalModels":true' in lib
    assert "purge_ogx_resources" in lib
    ogx_server = (WINGS_ROOT / "manifests" / "ogx-server-wings.yaml").read_text()
    ogx_pg = (WINGS_ROOT / "manifests" / "ogx-postgres-dev.yaml").read_text()
    sm3 = (WINGS_ROOT / "manifests" / "servicemesh3-operator.yaml").read_text()
    sm3_istio = (WINGS_ROOT / "manifests" / "servicemesh3-istio.yaml").read_text()
    assert "kind: OGXServer" in ogx_server
    assert "wings-ogx" in ogx_server
    assert "wings-ogx-postgres" in ogx_pg
    assert "servicemeshoperator3" in sm3
    assert "kind: OperatorGroup" not in sm3
    assert "kind: Istio" in sm3_istio
    assert "servicemesh_operator_csv_succeeded" in lib
    assert "servicemeshoperator3.v3.4.2" not in lib
    assert "ensure_kuadrant" in lib
    assert "ensure_connectivity_link_operator" in lib
    assert "wait_for_connectivity_link" in lib
    assert "connectivity-link-operator.yaml" in lib
    rhcl = (WINGS_ROOT / "manifests" / "connectivity-link-operator.yaml").read_text()
    assert "name: rhcl-operator" in rhcl
    assert "source: redhat-operators" in rhcl
    assert "channel: stable-1.4" in rhcl
    assert "kind: OperatorGroup" not in rhcl
    assert "rhcl_subscription_resolution_failed_msg" in lib
    assert "ResolutionFailed" in lib
    assert "ensure_authorino_tls" in lib
    assert "reconcile_maas_subscription" in lib
    assert "sync_llm_endpoint_configmap" in lib
    assert "purge_maas_resources()" in lib
    assert "check_secret_data_key" in check_py
    assert "agent secret MAAS_MODEL" in check_py
    assert "check_maas_crds" in check_py
    assert "check_ogx_managed" in check_py
    assert "check_ogx_server" in check_py
    assert "check_mcp_catalog" in check_py
    assert "check_agents_catalog" in check_py
    assert "check_evaluations_nav" in check_py
    assert "check_maas_ui" in check_py
    assert "check_kuadrant_ready" in check_py
    assert "maas.redhatworkshops.io" in check_py


def test_observability_check_demo_pure_logic():
    sys.path.insert(0, str(WINGS_ROOT / "scripts"))
    from check_demo import (
        dsci_metrics_storage_configured,
        limitador_uses_redis_storage,
        maas_telemetry_enabled,
        maas_usage_logging_enabled,
        uwm_config_enables_workload,
    )

    assert dsci_metrics_storage_configured('{"retention":"15d","size":"5Gi"}')
    assert not dsci_metrics_storage_configured("{}")
    assert not dsci_metrics_storage_configured("")

    assert uwm_config_enables_workload("enableUserWorkload: true\n")
    assert not uwm_config_enables_workload("enableUserWorkload: false\n")
    assert not uwm_config_enables_workload("")

    assert maas_telemetry_enabled('{"enabled":true,"metrics":{"captureUser":false}}')
    assert not maas_telemetry_enabled('{"enabled":false}')
    assert not maas_telemetry_enabled("")

    assert maas_usage_logging_enabled('{"usageLogging":true,"limitadorScrapeInterval":"30s"}')
    assert not maas_usage_logging_enabled('{"usageLogging":false}')
    assert not maas_usage_logging_enabled("")

    assert limitador_uses_redis_storage('{"redis":{"configSecretRef":{"name":"redis-config"}}}')
    assert not limitador_uses_redis_storage("{}")
    assert not limitador_uses_redis_storage("")
