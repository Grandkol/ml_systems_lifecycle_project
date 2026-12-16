"""Ручная проверка сохранённых результатов RAG. Airflow 3."""

from pathlib import Path

from airflow.sdk import DAG, Param, get_current_context, task

from pipeline import quality_gate as gate
from pipeline.run import publish as write_release
from pipeline.run import save

ROOT = Path("/project")
FILES = {
    "demo": "test_only.csv",
    "v6": "rag_v6_reviewed.csv",
    "candidate": "candidate.csv",
}


def destination(report):
    report_key = report["results_sha256"][:16] + "-" + report["dataset_sha256"][:16]
    return ROOT / "reports" / report["source"] / report_key


with DAG(
    dag_id="rag_release",
    schedule=None,
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 0},
    params={"source": Param("v6", type="string", enum=list(FILES))},
) as dag:

    @task
    def prepare():
        source = get_current_context()["params"]["source"]
        rows, _, hashes = gate.prepare(
            ROOT / "examples" / FILES[source], ROOT / "eval" / "cases_v2.jsonl"
        )
        if source != "demo" and any(row.get("version") == "test-only" for row in rows):
            raise ValueError("Тестовые данные разрешены только в demo")
        print("Источник", source, "строк", len(rows))
        return {"source": source, **hashes}

    @task
    def evaluate(inputs):
        source = inputs["source"]
        rows, cases, hashes = gate.prepare(
            ROOT / "examples" / FILES[source], ROOT / "eval" / "cases_v2.jsonl"
        )
        if any(inputs[name] != digest for name, digest in hashes.items()):
            raise ValueError("Входные файлы изменились после prepare")
        metrics = gate.evaluate(rows, cases)
        print(metrics["version"], metrics["points"], "/ 36")
        return {**inputs, **metrics}

    @task
    def validate(metrics):
        reasons = gate.validate(metrics)
        report = {
            **metrics,
            "passed": not reasons,
            "threshold": gate.THRESHOLD,
            "reasons": reasons,
            "synthetic": metrics["source"] == "demo",
        }
        save(destination(report) / "gate.json", report)
        if reasons:
            raise ValueError("BLOCKED: " + " | ".join(reasons))
        return report

    @task
    def publish(report):
        folder = destination(report)
        write_release(report, folder)
        print(
            "Тестовый манифест" if report["synthetic"] else "Манифест версии",
            folder / "release.json",
        )

    publish(validate(evaluate(prepare())))
