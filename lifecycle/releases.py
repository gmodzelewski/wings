from concurrent.futures import ThreadPoolExecutor
import hashlib
import json

import yaml

from .cluster import ROOT, get, identity, run


def helm_status(name, ns):
    listing = json.loads(run("helm", "list", "-n", ns, "--filter", f"^{name}$", "-o", "json"))
    return listing[0] if listing else None


def verify_release(entry, required=False):
    if "revision" in entry:
        status = helm_status(entry["name"], entry["namespace"])
        if not status or status["revision"] != entry["revision"]:
            raise RuntimeError(f"Helm revision changed: {entry['name']}")

    def verify(obj):
        live = get(*obj["ref"])
        if not live:
            if required:
                raise RuntimeError(f"Missing Helm resource: {obj['ref']}")
            return False
        meta = live["metadata"]
        if (meta["uid"] != obj["uid"] or
                meta.get("annotations", {}).get("meta.helm.sh/release-name") != entry["name"]):
            raise RuntimeError(f"Helm ownership changed: {obj['ref']}")

        return True

    with ThreadPoolExecutor(max_workers=5) as pool:
        return all(list(pool.map(verify, entry.get("resources", []))))


def install(state, name, ns, values, chart=None):
    chart = str(chart or ROOT / "charts" / name)
    args = [name, chart, "-n", ns, "-f", "-"]
    body = json.dumps(values)
    rendered = run("helm", "template", *args, body=body)
    digest = hashlib.sha256(rendered.encode()).hexdigest()
    releases = state.data["releases"]
    status = helm_status(name, ns)
    if name not in releases:
        if status:
            raise RuntimeError(f"Existing Helm release: {name}")
        releases[name] = dict(name=name, namespace=ns, scope=state.scope)
        state.save()
    entry = releases[name]
    if entry["namespace"] != ns:
        raise RuntimeError(f"Release namespace changed: {name}")
    complete = status and verify_release(entry)
    if not complete or status["status"] != "deployed" or digest != entry.get("digest"):
        print(f"Installing Helm release {name}", flush=True)
        run("helm", "upgrade", "--install", *args, "--timeout", "8m", body=body)
    else:
        return
    resources = []
    for obj in yaml.safe_load_all(rendered):
        if not obj:
            continue
        kind, key, namespace = identity(obj)
        ref = [kind, key, namespace or ns]
        live = get(*ref)
        if not live:
            raise RuntimeError(f"Missing Helm resource: {ref}")
        resources.append(dict(ref=ref, uid=live["metadata"]["uid"]))
    entry.update(digest=digest, resources=resources, revision=helm_status(name, ns)["revision"])
    state.save()


def remove(state, name):
    entry = state.data["releases"].get(name)
    if not entry:
        return
    ns = entry["namespace"]
    if helm_status(name, ns):
        if not entry.get("resources"):
            raise RuntimeError(f"Unverified release {name}. Inspect and retry the installation first.")
        verify_release(entry)
        print(f"Removing Helm release {name}", flush=True)
        run("helm", "uninstall", name, "-n", ns, "--wait", "--timeout", "8m")
    del state.data["releases"][name]
    state.save()
