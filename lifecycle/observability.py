from .cluster import APPS, MONITORING, get


def authorize_monitoring(state):
    if not get("validatingadmissionpolicy", "authorize-cr-writes.observability.openshift.io"):
        return
    resources = {
        "odh-observability": ["servicemonitors", "servicemonitors/bearertokenfile",
                              "monitoringstacks", "monitoringstacks/crossnamespace",
                              "perses", "persesdashboards", "persesdatasources"],
        "maas-controller": ["persesdashboards", "persesdatasources"],
        "kserve-module-controller-manager": ["persesdashboards"],
        "dashboard-operator": ["persesdashboards", "persesdatasources"],
    }
    for account, allowed in resources.items():
        name = f"wings-coo-{account}"
        metadata = dict(name=name, namespace=MONITORING)
        api = "rbac.authorization.k8s.io"
        rules = [dict(apiGroups=["authorization.observability.openshift.io"],
                      resources=allowed, verbs=["create", "update", "delete"])]
        state.ensure(dict(apiVersion=f"{api}/v1", kind="Role", metadata=metadata, rules=rules))
        state.ensure(dict(apiVersion=f"{api}/v1", kind="RoleBinding", metadata=metadata,
                          roleRef=dict(apiGroup=api, kind="Role", name=name),
                          subjects=[dict(kind="ServiceAccount", name=account, namespace=APPS)]))


def dashboard(state, flags):
    ref = ("odhdashboardconfig", "odh-dashboard-config", APPS)
    for name in flags:
        state.field(ref, ["spec", "dashboardConfig", name], name != "disableLMEval")
