"""Регистрация промптов и запись пробного запроса в MLflow."""

import argparse
import hashlib
import json
import os
from urllib.request import Request, urlopen

from app import config

API = "http://127.0.0.1:" + os.getenv("RAG_PORT", "8000")


def call(path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    request = Request(
        API + path, data=data, headers={"Content-Type": "application/json"}
    )
    with urlopen(request, timeout=120) as response:
        return json.load(response)


def main(run_id):
    import mlflow
    from mlflow.genai import load_prompt, register_prompt
    from mlflow.tracking import MlflowClient

    uri = os.getenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000")
    mlflow.set_tracking_uri(uri)
    mlflow.set_registry_uri(uri)
    client = MlflowClient()
    run = client.get_run(run_id)
    experiment = client.get_experiment(run.info.experiment_id)
    if experiment.name != "ml-interview-assistant" or run.info.status != "FINISHED":
        raise SystemExit("Нужен завершённый run из ml-interview-assistant.")
    mlflow.set_experiment(experiment_id=run.info.experiment_id)
    version = call("/version")["version"]
    if version != config.VERSION or version == "local-dev":
        raise SystemExit("Проверь RAG_VERSION и версию работающего контейнера.")
    if (
        len(version) == 32
        and all(ch in "0123456789abcdef" for ch in version.lower())
        and version != run_id
    ):
        raise SystemExit("Run ID сервиса отличается от выбранного.")
    print("Run:", run_id, run.data.tags.get("mlflow.runName"), "API:", version)
    print("quality_score:", run.data.metrics.get("quality_score"))
    templates = {}
    for role, path in [("answer", config.PROMPT), ("validator", config.VALIDATOR)]:
        text = path.read_text(encoding="utf-8")
        if "{context}" not in text or "{{context}}" in text:
            raise SystemExit(f"Ожидается шаблон Python с {{context}} в {path}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        hash_tag = "prompt_hash" if role == "answer" else "validator_prompt_hash"
        for tag in (hash_tag, f"registry.{role}.sha256"):
            if run.data.tags.get(tag) not in (None, digest):
                raise SystemExit(f"{tag} не совпадает с {path}. Сверь артефакты run.")
        if not run.data.tags.get(hash_tag):
            print(
                f"В запуске нет тега {hash_tag}. Связь с исходным файлом основана на выбранном Run ID."
            )
        templates[role] = (text.replace("{context}", "{{context}}"), digest)

    tags = {"eval_run_id": run_id, "rag_version": version}
    for role, (template, digest) in templates.items():
        uri_tag = f"registry.{role}.uri"
        prompt_uri = run.data.tags.get(uri_tag)
        if not prompt_uri:
            name = "ml_interview_" + role
            prompt = register_prompt(
                name=name,
                template=template,
                commit_message=f"RAG {version}, eval {run_id}, sha256 {digest}",
            )
            prompt_uri = f"prompts:/{name}/{prompt.version}"
        if load_prompt(prompt_uri).template != template:
            raise SystemExit(f"Содержимое {prompt_uri} отличается от локального файла")
        client.set_tag(run_id, uri_tag, prompt_uri)
        client.set_tag(run_id, f"registry.{role}.sha256", digest)
        tags[role + "_uri"] = prompt_uri
        print(role, prompt_uri)

    with mlflow.start_span(name="rag_api_ask") as span:
        span.set_inputs({"method": "POST", "route": "/ask", "example": "dropout"})
        result = call("/ask", {"question": "Что такое Dropout?"})
        if result.get("version") != version or not result.get("answer", "").strip():
            raise ValueError("Неверная версия или пустой ответ")
        request_id = result["request_id"]
        span.set_outputs(
            {
                "request_id": request_id,
                "version": version,
                "answer_chars": len(result["answer"]),
            }
        )
        mlflow.update_current_trace(tags={**tags, "request_id": request_id})
    client.set_tag(run_id, "demo_request_id", request_id)
    print("request_id:", request_id)
    print("Проверь Prompts и Traces в", uri)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    main(parser.parse_args().run_id)
