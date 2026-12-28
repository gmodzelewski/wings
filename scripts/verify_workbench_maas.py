"""Run inside the workbench: verify injected config, inference and auth enforcement.

Never print keys or provider responses. No direct-provider fallback is permitted.
"""

import os
import sys
from urllib.parse import urlsplit

import requests


def verify(models):
    keys = ("JUDGE_API_KEY", "JUDGE_BASE_URL", "JUDGE_MODEL", "MAAS_API_KEY", "MAAS_BASE_URL", "MAAS_MODEL")
    config = {key: os.environ.get(key, "").strip() for key in keys}
    key = config.get("JUDGE_API_KEY", "")
    if not key.startswith("sk-oai-"):
        raise RuntimeError("Workbench is missing JUDGE_API_KEY; configure individual secretKeyRef entries for wings-judge-llm and restart the workbench")
    base = config["JUDGE_BASE_URL"].rstrip("/")
    if "maas.redhatworkshops.io" in urlsplit(base).netloc:
        raise RuntimeError("Judge configuration bypasses the local MaaS gateway")
    for prefix in ("MAAS", "JUDGE"):
        if config.get(f"{prefix}_API_KEY") != key or config.get(f"{prefix}_BASE_URL") != base:
            raise RuntimeError(f"{prefix} config does not use the validated MaaS gateway/key")
    origin = urlsplit(base)
    api = f"{origin.scheme}://{origin.netloc}/maas-api/v1/models"
    auth = {"Authorization": f"Bearer {key}"}
    response = requests.get(api, headers=auth, timeout=60)
    if response.status_code != 200:
        raise RuntimeError(f"MaaS model listing: HTTP {response.status_code}")
    data = response.json()
    listed = {m["id"] for m in data.get("data", [])}
    if not set(models).issubset(listed):
        raise RuntimeError(f"MaaS model list missing: {sorted(set(models) - listed)}")
    print(f"PASS MaaS model listing: {len(models)} catalog models")
    root = base.rsplit("/", 2)[0]
    for model in models:
        print(f"Checking MaaS inference: {model}", flush=True)
        url = f"{root}/{model}/v1/chat/completions"
        payload = {"model": model, "messages": [{"role": "user", "content": "Say hello."}], "max_tokens": 8}
        response = requests.post(url, headers=auth, json=payload, timeout=330)
        if response.status_code != 200 or not response.json().get("choices"):
            raise RuntimeError(f"{model}: MaaS inference failed (HTTP {response.status_code})")
        print(f"PASS authenticated inference: {model}", flush=True)
        for label, headers in (("no key", {}), ("invalid key", {"Authorization": "Bearer sk-oai-invalid-verification-key"})):
            response = requests.post(url, headers=headers, json=payload, timeout=30)
            if response.status_code not in (401, 403):
                raise RuntimeError(f"{model}: {label} returned HTTP {response.status_code}; expected 401/403")
            print(f"PASS auth rejects {label}: {model}")
    print("PASS workbench Secret environment and MaaS end-to-end verification")


if __name__ == "__main__":
    verify(sys.argv[1:])
