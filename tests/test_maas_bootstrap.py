"""Fresh-cluster MaaS resource ordering regressions."""

from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def run_bootstrap(script):
    return subprocess.run(
        ["bash", "-c", 'source "$1"\n' + script, "test", str(ROOT / "scripts/wings_lib.sh")],
        capture_output=True,
        text=True,
        timeout=10,
    )


def test_authorino_bootstrap_waits_for_service_and_resource():
    result = run_bootstrap('''
attempt=0
oc() { [[ "$attempt" -ge 2 ]] && echo authorino/authorino; }
authorino_service_name() { [[ "$attempt" -ge 2 ]]; }
sleep() { attempt=$((attempt + 1)); }
wait_for_authorino_resources 12
echo "attempts=$attempt"
''')
    assert result.returncode == 0, result.stderr
    assert "attempts=2" in result.stdout


def test_authorino_bootstrap_fails_when_resources_never_appear():
    result = run_bootstrap('''
oc() { return 1; }
sleep() { :; }
wait_for_authorino_resources 6
echo UNEXPECTED_SUCCESS
''')
    assert result.returncode != 0
    assert "did not appear" in result.stderr
    assert "UNEXPECTED_SUCCESS" not in result.stdout


def test_authorino_tls_does_not_patch_before_certificate_exists():
    result = run_bootstrap('''
authorino_service_name() { echo authorino-authorino-authorization; }
oc() {
  case "$1" in
    get) echo authorino ;;
    wait) echo "certificate unavailable" >&2; return 9 ;;
    patch) echo UNEXPECTED_PATCH ;;
  esac
}
ensure_authorino_tls
''')
    assert result.returncode == 9
    assert "UNEXPECTED_PATCH" not in result.stdout


def test_fresh_install_creates_gateway_before_waiting_for_maas_api():
    names = (
        "enable_maas_operator", "ensure_kuadrant", "wait_for_authorino_resources",
        "ensure_authorino_tls", "wait_for_kuadrant_ready", "ensure_maas_postgres",
        "wait_for_maas_crds", "ensure_maas_gateway", "wait_for_maas_namespace",
        "patch_maas_gateway_tls", "ensure_maas_gateway_route",
        "wait_for_pod_grep", "bootstrap_maas_upstream_secret",
    )
    script = '\n'.join(f'{name}() {{ echo {name}; }}' for name in names)
    script += '''
oc() {
  echo "oc $*"
  if [[ "$1 $2" == "rollout status" ]]; then return 19; fi
}
enable_maas
'''
    result = run_bootstrap(script)
    assert result.returncode == 19, result.stdout + result.stderr
    assert result.stdout.index("ensure_maas_gateway\n") < result.stdout.index("wait_for_maas_namespace\n")
    assert result.stdout.index("wait_for_authorino_resources\n") < result.stdout.index("ensure_authorino_tls\n")
    assert result.stdout.index("ensure_maas_gateway_route\n") < result.stdout.index("oc wait deployment/maas-api")
    assert result.stdout.index("--for=create --timeout=300s") < result.stdout.index("oc rollout status deployment/maas-api")
