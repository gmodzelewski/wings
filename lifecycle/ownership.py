import json
import uuid

from .cluster import (SYSTEM, create, document, get, identity, lookup, namespace, patch,
                      pointer, run, set_field, version_guard)

OWNER = "wings.demo/installation"
STATE = "wings-inventory"


class Inventory:
    def __init__(self, project, initialize=False):
        self.cluster = get("clusterversion", "version")["spec"]["clusterID"]
        self.project = project
        self.scope = "platform"
        self.config = get("configmap", STATE, SYSTEM)
        if self.config:
            self.data = json.loads(self.config["data"]["inventory"])
            if self.data["cluster"] != self.cluster or self.data["project"] != project:
                raise RuntimeError("Inventory belongs to another cluster or project")
        elif initialize:
            if not get("namespace", SYSTEM):
                create(document("Namespace", SYSTEM))
            self.data = dict(version=1, cluster=self.cluster, project=project,
                             id=str(uuid.uuid4()), entries=[], releases={}, completed=[])
            self.save()
        else:
            self.data = None

    def save(self):
        payload = {"inventory": json.dumps(self.data, separators=(",", ":"))}
        if self.config:
            self.config["data"] = payload
            self.config = json.loads(run("oc", "replace", "-f", "-", "-o", "json",
                                         body=json.dumps(self.config)))
        else:
            self.config = create(document("ConfigMap", STATE, SYSTEM, data=payload))

    def record(self, action, ref, **fields):
        entry = dict(action=action, ref=list(ref), scope=self.scope, **fields)
        self.data["entries"].append(entry)
        self.save()
        return entry

    def ensure(self, obj, shared=False):
        ref = list(identity(obj))
        live = get(*ref)
        record = next((e for e in self.data["entries"] if e["action"] == "created"
                       and e["ref"] == ref), None)
        if live:
            meta = live["metadata"]
            if not record and shared:
                return live
            if (not record or meta.get("labels", {}).get(OWNER) != self.data["id"]
                    or record.get("uid", meta["uid"]) != meta["uid"]):
                raise RuntimeError(f"Ownership conflict: {ref}")
        else:
            obj["metadata"].setdefault("labels", {})[OWNER] = self.data["id"]
            if not record:
                record = self.record("created", ref)
            live = create(obj)
        if record.get("uid") != live["metadata"]["uid"]:
            record["uid"] = live["metadata"]["uid"]
            self.save()
        return live

    def field(self, ref, path, value):
        live = get(*ref)
        if not live:
            raise RuntimeError(f"Missing resource {ref}")
        previous = lookup(live, path)
        if previous == {"value": value}:
            return
        existing = next((e for e in self.data["entries"] if e["action"] == "modified"
                         and e["ref"] == list(ref) and e["path"] == list(path)), None)
        if existing:
            if existing["uid"] != live["metadata"]["uid"] or previous not in (
                    existing["before"], {"value": existing["after"]}):
                raise RuntimeError(f"Configuration drift: {ref} {path}")
            existing["after"] = value
            self.save()
        else:
            self.record("modified", ref, path=list(path), uid=live["metadata"]["uid"],
                        before=previous, after=value)
        for attempt in range(8):
            try:
                patch(*ref, [version_guard(live), set_field(live, path, value)])
                if isinstance(value, dict):
                    saved = lookup(get(*ref), path)
                    if saved and saved["value"] != value:
                        record = next(e for e in self.data["entries"]
                                      if e["ref"] == list(ref) and e.get("path") == list(path))
                        record["after"] = saved["value"]
                        self.save()
                return
            except RuntimeError:
                new = get(*ref)
                if (attempt == 7 or new["metadata"]["resourceVersion"] == live["metadata"]["resourceVersion"]
                        or new["metadata"]["uid"] != live["metadata"]["uid"] or lookup(new, path) != previous):
                    raise
                live = new

    def forget(self, entry):
        self.data["entries"].remove(entry)
        self.save()

    def undo(self, entry):
        ref = entry["ref"]
        live = get(*ref)
        if live:
            meta = live["metadata"]
            if entry.get("uid", meta["uid"]) != meta["uid"]:
                raise RuntimeError(f"Replaced object: {ref}")
            if entry["action"] == "generated":
                if meta.get("labels", {}).get("app.kubernetes.io/managed-by") != "ogx-operator":
                    raise RuntimeError(f"OGX ownership changed: {ref}")
                run("oc", "delete", ref[0], ref[1], *namespace(ref[2]), "--timeout=240s")
            elif entry["action"] == "created":
                if meta.get("labels", {}).get(OWNER) != self.data["id"]:
                    raise RuntimeError(f"Lost ownership: {ref}")
                if ref[0] == "namespace":
                    print(f"Retaining namespace {ref[1]} to protect user resources")
                    return
                run("oc", "delete", ref[0], ref[1], *namespace(ref[2]), "--timeout=240s")
            else:
                path = entry["path"]
                value = lookup(live, path)
                if value != entry["before"]:
                    if value != {"value": entry["after"]}:
                        raise RuntimeError(f"Changed externally: {ref} {path}")
                    change = {"op": "remove", "path": pointer(path)}
                    if entry["before"]:
                        change = set_field(live, path, entry["before"]["value"])
                    patch(*ref, [version_guard(live), change])
        self.forget(entry)

    def verify_owned(self, scopes):
        for entry in self.data["entries"]:
            if entry["scope"] not in scopes:
                continue
            live = get(*entry["ref"])
            if not live:
                continue
            meta = live["metadata"]
            if entry.get("uid") != meta["uid"]:
                raise RuntimeError(f"Replaced or unverified object: {entry['ref']}")
            if entry["action"] == "created" and meta.get("labels", {}).get(OWNER) != self.data["id"]:
                raise RuntimeError(f"Lost ownership: {entry['ref']}")
            if entry["action"] == "generated" and meta.get("labels", {}).get(
                    "app.kubernetes.io/managed-by") != "ogx-operator":
                raise RuntimeError(f"OGX ownership changed: {entry['ref']}")

    def rollback(self, scope):
        for entry in list(reversed(self.data["entries"])):
            if entry["scope"] == scope:
                self.undo(entry)
