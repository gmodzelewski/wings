"""Render matching MaaS subscription/auth model lists for the selected catalog."""

import json
import sys


def governance(project, namespace, subscription, models):
    refs = [{"name": model, "namespace": project} for model in dict.fromkeys(models)]
    if not refs:
        raise ValueError("MaaS catalog cannot be empty")
    subjects = {"groups": [{"name": "system:authenticated"}], "users": []}
    items = []
    for kind, spec in (
        ("MaaSSubscription", {
            "owner": subjects,
            "modelRefs": [dict(ref, tokenRateLimits=[{"limit": 1000000, "window": "1m"}]) for ref in refs],
        }),
        ("MaaSAuthPolicy", {"subjects": subjects, "modelRefs": refs}),
    ):
        items.append({
            "apiVersion": "maas.opendatahub.io/v1alpha1", "kind": kind,
            "metadata": {"name": subscription, "namespace": namespace,
                         "labels": {"app.kubernetes.io/part-of": "wings-demo"}},
            "spec": spec,
        })
    return {"apiVersion": "v1", "kind": "List", "items": items}


if __name__ == "__main__":
    json.dump(governance(*sys.argv[1:4], sys.argv[4:]), sys.stdout)
