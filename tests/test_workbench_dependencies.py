"""Verify installer uses the checkout's compatible notebook requirements."""

from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def test_pip_install_streams_local_requirements(tmp_path):
    arguments = tmp_path / "arguments"
    requirements = tmp_path / "requirements"
    script = '''source "$1"
workbench_pod() { echo wings-demo-0; }
oc() { printf '%s\n' "$@" > "$TEST_ARGUMENTS"; cat > "$TEST_REQUIREMENTS"; }
TEST_ARGUMENTS="$2"
TEST_REQUIREMENTS="$3"
pip_install
'''
    result = subprocess.run(
        ["bash", "-c", script, "test", str(ROOT / "scripts/wings_lib.sh"), str(arguments), str(requirements)],
        capture_output=True, text=True, timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert "-i\n" in arguments.read_text()
    assert "python3\n-m\npip\ninstall" in arguments.read_text()
    assert "/dev/stdin" in arguments.read_text()
    assert requirements.read_bytes() == (ROOT / "demo/agent-tracing/requirements.txt").read_bytes()
    assert "click==8.1.8" in requirements.read_text()
    assert "huggingface-hub>=0.34.0,<1.17" in requirements.read_text()
