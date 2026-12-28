import json
import sys
import tempfile
import time
from pathlib import Path
from uuid import UUID


def verify_card(card, job, score):
    if card["metadata"]["evaluation_job_id"] != job:
        raise RuntimeError("Unexpected evaluation ID in MLflow artifact")
    results = card["results"]
    if results["status"]["state"] != "completed":
        raise RuntimeError("Evaluation card is incomplete")
    benchmark, = results["benchmarks"]
    if benchmark["id"] != "arc_easy" or benchmark["status"] != "completed":
        raise RuntimeError("Expected a completed ARC Easy benchmark")
    if score not in (benchmark["metrics"]["acc"], benchmark["metrics"]["acc_norm"]):
        raise RuntimeError("Evaluation score differs from MLflow metrics")


def finalize(client, job):
    job = str(UUID(job))
    experiment = client.get_experiment_by_name("wings-evalhub")
    for attempt in range(24):
        metrics = client.search_runs([experiment.experiment_id], f"tags.mlflow.runName = '{job}_0'")
        cards = client.search_runs([experiment.experiment_id], f"tags.evaluation_job_id = '{job}'")
        if len(cards) == 1 and len(metrics) == 1 and metrics[0].info.status == "FINISHED":
            card_id = cards[0].info.run_id
            if any(a.path == "evaluation-card.json" for a in client.list_artifacts(card_id)):
                break
        time.sleep(5)
    else:
        raise RuntimeError(f"Missing or ambiguous MLflow results for {job}")
    with tempfile.TemporaryDirectory() as directory:
        path = client.download_artifacts(card_id, "evaluation-card.json", directory)
        verify_card(json.loads(Path(path).read_text()), job, metrics[0].data.metrics["overall_score"])
    if cards[0].info.status == "RUNNING":
        client.set_terminated(card_id, status="FINISHED")
        print(f"Closed completed evaluation card run {card_id}")
    if client.get_run(card_id).info.status != "FINISHED":
        raise RuntimeError("MLflow evaluation card run is not finished")
    print(f"PASS MLflow evaluation {metrics[0].info.run_id} and card {card_id}")


if __name__ == "__main__":
    from mlflow import MlflowClient
    client = MlflowClient()
    for job in sys.argv[1:]:
        finalize(client, job)
