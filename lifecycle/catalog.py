import json
from urllib.request import Request, urlopen

from . import releases
from .cluster import INGRESS, get, run, until
from .foundation import decode, secret
from .platform import gateway_host
from .profile import CATALOG, UPSTREAM, upstream as load_credentials

GATEWAY_KEY = "wings-maas-gateway-api-key"


def api(path, payload=None, method=None, key=None):
    token = key if key else run("oc", "whoami", "-t")
    url = f"https://{gateway_host()}{path}"
    request = Request(url, method=method, data=json.dumps(payload).encode() if payload else None,
                      headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urlopen(request, timeout=100) as response:
        body = response.read()
        return json.loads(body) if body else None


def credentials(state, model):
    ns = state.project
    base = f"https://{gateway_host()}/{ns}/{model}/v1"
    current = get("secret", GATEWAY_KEY, ns)
    if current:
        key = decode(current, "api-key")
    else:
        if state.data.get("keyID"):
            revoke(state)
        result = api("/maas-api/v1/api-keys", dict(name="wings-" + state.data["id"][:8],
                     subscription=CATALOG["subscription"], expiresIn="90d"))
        if "id" not in result:
            raise RuntimeError(f"Unknown key response fields {list(result)}")
        state.data["keyID"] = result["id"]
        state.save()
        key = result["key"]
    secret(state, ns, GATEWAY_KEY, {"api-key": key})
    values = {}
    for prefix in ("MAAS", "JUDGE"):
        values.update({prefix + "_API_KEY": key, prefix + "_BASE_URL": base, prefix + "_MODEL": model})
    judge = secret(state, ns, "wings-judge-llm", values)
    if any(decode(judge, field) != value for field, value in values.items()):
        raise RuntimeError("Judge credentials differ from the selected gateway. Reset the demo first.")
    return base, judge["metadata"]["resourceVersion"]


def revoke(state):
    if state.data.get("keyID"):
        api("/maas-api/v1/api-keys/" + state.data["keyID"], method="DELETE")
        del state.data["keyID"]
        state.save()


def install(state, model):
    state.scope = "catalog"
    values = load_credentials()
    upstream = secret(state, state.project, UPSTREAM, values, {
        "inference.llm-d.ai/ipp-managed": "true", "inference.networking.k8s.io/bbr-managed": "true"})
    if any(decode(upstream, k) != v for k, v in values.items()):
        raise RuntimeError("Upstream credentials have changed. Reset the demo first.")
    releases.install(state, "wings-catalog", state.project, {})
    routes = set()
    for name in CATALOG["models"]:
        def model_route():
            status = (get("maasmodelref", name, state.project) or {}).get("status", {})
            if status.get("phase") == "Ready":
                return status.get("httpRouteName")
            return None

        routes.add(state.project + "." + until(name, model_route))

    def filters_ready():
        source = get("envoyfilter", "payload-processing-external-model-routes", INGRESS)
        if source:
            names = {route_name(patch) for patch in source["spec"]["configPatches"]}
            if routes.issubset(names):
                return source
        return None

    source = until("external model filters", filters_ready)
    align_processing(state, source, routes)
    return credentials(state, model)


def route_name(patch):
    name = patch["match"]["routeConfiguration"]["vhost"]["route"]["name"]
    return name.rsplit(".", 1)[0]


def align_processing(state, source, routes):
    spec = source["spec"]
    patches = []
    for patch in spec["configPatches"]:
        if route_name(patch) not in routes:
            continue
        config = patch["patch"]["value"]["typed_per_filter_config"]
        mode = config["envoy.filters.http.ext_proc.external-model"]["overrides"]["processing_mode"]
        if mode["request_body_mode"] != "BUFFERED":
            raise RuntimeError("Review external model processing modes for this gateway version")
        mode["request_body_mode"] = "NONE"
        patches.append(patch)
    if not patches:
        raise RuntimeError("No matching gateway routes")
    state.ensure(dict(apiVersion=source["apiVersion"], kind="EnvoyFilter",
                      metadata=dict(name="wings-external-model-processing", namespace=INGRESS),
                      spec=dict(workloadSelector=spec["workloadSelector"],
                                priority=spec["priority"] + 1, configPatches=patches)))
