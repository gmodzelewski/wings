"""Unit tests for wings_env secret/env loading."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

WINGS_ROOT = Path(__file__).resolve().parent.parent
AGENT_TRACING = WINGS_ROOT / "demo" / "agent-tracing"
sys.path.insert(0, str(AGENT_TRACING))

import wings_env  # noqa: E402


@pytest.fixture(autouse=True)
def clear_maas_env(monkeypatch):
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    for key in wings_env.WINGS_SECRET_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(wings_env, "WINGS_SECRET_DIR", Path("/nonexistent-wings-secret"))


def test_workbench_missing_mount_is_reported_before_model_defaults(monkeypatch):
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "api.cluster.local")
    with pytest.raises(RuntimeError, match="missing from the workbench environment"):
        wings_env.ensure_maas_env()


def test_require_secret_rejects_missing_mount():
    with pytest.raises(RuntimeError, match="missing from the workbench environment"):
        wings_env.ensure_maas_env(require_secret=True)


def test_workbench_uses_injected_secret_environment_without_mount(monkeypatch):
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "api.cluster.local")
    for prefix in ("MAAS", "JUDGE"):
        monkeypatch.setenv(f"{prefix}_MODEL", "qwen38-27b")
        monkeypatch.setenv(f"{prefix}_BASE_URL", "https://maas.example/v1")
        monkeypatch.setenv(f"{prefix}_API_KEY", "sk-oai-injected")
    wings_env.ensure_maas_env(require_secret=True)
    assert os.environ["JUDGE_API_KEY"] == "sk-oai-injected"
    assert os.environ["MAAS_BASE_URL"] == "https://maas.example/v1"


def test_empty_mounted_config_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(wings_env, "WINGS_SECRET_DIR", tmp_path)
    (tmp_path / "MAAS_MODEL").write_text("\n")
    (tmp_path / "MAAS_BASE_URL").write_text("\n")
    with pytest.raises(RuntimeError, match="MAAS_MODEL, MAAS_BASE_URL"):
        wings_env.ensure_maas_env()


def test_ensure_maas_env_uses_module_defaults_without_mount(monkeypatch):
    wings_env.ensure_maas_env()
    assert os.environ["MAAS_MODEL"] == wings_env.DEFAULT_MAAS_MODEL
    assert os.environ["MAAS_BASE_URL"] == wings_env.DEFAULT_MAAS_BASE_URL
    assert os.environ["MAAS_API_KEY"] == wings_env.DEFAULT_MAAS_API_KEY


def test_ensure_maas_env_loads_from_secret_mount(tmp_path, monkeypatch):
    monkeypatch.setattr(wings_env, "WINGS_SECRET_DIR", tmp_path)
    (tmp_path / "MAAS_MODEL").write_text("gpt-oss-120b\n")
    (tmp_path / "MAAS_BASE_URL").write_text("https://example.test/v1\n")
    (tmp_path / "MAAS_API_KEY").write_text("sk-test\n")

    wings_env.ensure_maas_env()

    assert os.environ["MAAS_MODEL"] == "gpt-oss-120b"
    assert os.environ["MAAS_BASE_URL"] == "https://example.test/v1"
    assert os.environ["MAAS_API_KEY"] == "sk-test"


def test_ensure_maas_env_fails_when_mount_missing_required_keys(tmp_path, monkeypatch):
    monkeypatch.setattr(wings_env, "WINGS_SECRET_DIR", tmp_path)
    (tmp_path / "JUDGE_MODEL").write_text("gpt-oss-120b\n")

    with pytest.raises(RuntimeError, match="MAAS_MODEL"):
        wings_env.ensure_maas_env()


@pytest.mark.parametrize("host", ["maas-gateway.apps.example.com", "openshift-ai-inference.example"])
def test_secret_loader_preserves_gateway_config(tmp_path, monkeypatch, host):
    """Never replace MaaS governance with a direct upstream URL/key."""
    monkeypatch.setattr(wings_env, "WINGS_SECRET_DIR", tmp_path)
    base = f"https://{host}/my-first-model/qwen38-27b/v1"
    for prefix in ("MAAS", "JUDGE"):
        (tmp_path / f"{prefix}_MODEL").write_text("qwen38-27b")
        (tmp_path / f"{prefix}_BASE_URL").write_text(base)
        (tmp_path / f"{prefix}_API_KEY").write_text("sk-oai-test")
    wings_env.ensure_maas_env()
    for prefix in ("MAAS", "JUDGE"):
        assert os.environ[f"{prefix}_BASE_URL"] == base
        assert os.environ[f"{prefix}_API_KEY"] == "sk-oai-test"


def test_ensure_maas_env_falls_back_to_judge_api_key(tmp_path, monkeypatch):
    monkeypatch.setattr(wings_env, "WINGS_SECRET_DIR", tmp_path)
    (tmp_path / "MAAS_MODEL").write_text("gpt-oss-120b\n")
    (tmp_path / "MAAS_BASE_URL").write_text("https://example.test/v1\n")
    (tmp_path / "JUDGE_API_KEY").write_text("sk-oai-test-key\n")

    wings_env.ensure_maas_env()

    assert os.environ["MAAS_API_KEY"] == "sk-oai-test-key"


def test_print_secret_key_status_masks_values(capsys, monkeypatch):
    monkeypatch.setenv("MAAS_API_KEY", "sk-secret")
    wings_env.print_secret_key_status("MAAS_API_KEY")
    assert capsys.readouterr().out.strip() == "MAAS_API_KEY=set"

    monkeypatch.setenv("MAAS_API_KEY", "unused")
    wings_env.print_secret_key_status("MAAS_API_KEY")
    assert capsys.readouterr().out.strip() == "MAAS_API_KEY=unused"
