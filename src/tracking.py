import mlflow
import pandas as pd

from pathlib import Path
from src.evaluation import calculate_metrics
from src.utils import get_environment_info, get_file_hash, get_git_commit


def setup_mlflow(
    tracking_uri: str,
    experiment_name: str
) -> None:
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(experiment_name)


def log_experiment(
    run_name: str,
    params: dict,
    metrics: dict,
    tags: dict,
    artifacts: dict
) -> str:
    with mlflow.start_run(run_name=run_name) as run:
        run_id = run.info.run_id

        mlflow.log_params(params=params)
        mlflow.log_metrics(metrics=metrics)
        mlflow.set_tags(tags=tags)

        for folder, files in artifacts.items():
            for path in files:
                mlflow.log_artifact(
                    local_path=str(path),
                    artifact_path=folder
                )


    return run_id