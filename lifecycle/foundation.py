import base64
import secrets

from . import releases
from .cluster import APPS, MONITORING, SYSTEM, INFRA, document, get, rollout, until, ready


def secret(state, ns, name, fields, labels=None):
    obj = document("Secret", name, ns, stringData=fields)
    if labels:
        obj["metadata"]["labels"] = labels
    return state.ensure(obj)


def decode(obj, key):
    return base64.b64decode(obj["data"][key]).decode()


def database(state, ns, db):
    return secret(state, ns, f"wings-{db}-postgres",
                  dict(POSTGRES_USER=db, POSTGRES_DB=db, POSTGRES_PASSWORD=secrets.token_hex(24)))


def foundation(state, monitoring=True, maas=True):
    if maas:
        state.ensure(document("Namespace", INFRA), shared=True)
        if not get("secret", "maas-db-config", INFRA):
            db = database(state, APPS, "maas")
            password = decode(db, "POSTGRES_PASSWORD")
            url = f"postgresql://maas:{password}@wings-maas-postgres.{APPS}.svc:5432/maas?sslmode=disable"
            secret(state, INFRA, "maas-db-config", dict(DB_CONNECTION_URL=url))
    if monitoring:
        secret(state, MONITORING, "wings-usage-storage", dict(
            access_key_id="wings", access_key_secret=secrets.token_hex(24),
            bucketnames="loki", region="us-east-1",
            endpoint=f"http://wings-minio.{MONITORING}.svc:9000"))
    postgres = any(e["ref"] == ["secret", "wings-maas-postgres", APPS]
                   for e in state.data["entries"])
    releases.install(state, "wings-foundation", SYSTEM, dict(monitoring=monitoring, postgres=postgres))
    if postgres:
        rollout("wings-maas-postgres", APPS)
    if monitoring:
        rollout("wings-minio", MONITORING)
        until("usage storage bucket", lambda: ready(get("job", "wings-create-buckets", MONITORING), "Complete"))
