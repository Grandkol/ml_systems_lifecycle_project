"""Контрольный прогон Docker API. Запуск из корня проекта в WSL."""

import argparse
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import mlflow
import pandas as pd

from app import config as cfg

SERVICE_VERSION = "rag_qwen_v6"
EXPERIMENT = "ml-interview-assistant"
API = "http://127.0.0.1:" + os.getenv("RAG_PORT", "8000")
HTTP = build_opener(ProxyHandler({}))
EVAL = cfg.ROOT / "src/eval"
CASES = EVAL / "cases_v2.jsonl"
RUBRIC = EVAL / "rubric.md"

OUT = cfg.ROOT / "src/artifacts" / SERVICE_VERSION
REFUSAL = "В предоставленном конспекте недостаточно информации."


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def call(route, payload=None):
    raw = json.dumps(payload).encode() if payload is not None else None
    req = Request(API + route, raw, {"Content-Type": "application/json"})
    try:
        res = HTTP.open(req, timeout=180)
    except HTTPError as exc:
        res = exc
    with res:
        return res.status, json.load(res), res.headers.get("X-Request-ID")


def snapshot():
    docker = [
        "docker",
        "inspect",
        "--format",
        "{{.Id}} {{.Image}} {{.State.StartedAt}}",
        "rag-api",
    ]
    container, image, started = subprocess.check_output(docker, text=True).split()
    port = subprocess.check_output(["docker", "port", container, "8000/tcp"], text=True)
    require(
        API.removeprefix("http://") in port.splitlines(),
        "Проверь RAG_PORT и контейнер rag-api",
    )
    files = {
        "prompt_hash": cfg.PROMPT,
        "validator_prompt_hash": cfg.VALIDATOR,
        "index_hash": cfg.INDEX,
        "chunks_hash": cfg.CHUNKS,
    }
    tags = {k: sha(v) for k, v in files.items()}
    hashes = subprocess.check_output(
        [
            "docker",
            "exec",
            container,
            "sha256sum",
            "/prompts/main.txt",
            "/prompts/validator.txt",
            "/data/faiss.index",
            "/data/chunks.jsonl",
        ],
        text=True,
    )
    require(
        list(tags.values()) == [line.split()[0] for line in hashes.splitlines()],
        "Файлы внутри контейнера отличаются от локальных. Перезапусти rag-api.",
    )
    status, health, _ = call("/health")
    require(status == 200 and health.get("status") == "ok", "Ошибка /health")
    status, info, _ = call("/version")
    require(
        status == 200 and info.get("version") == cfg.VERSION == SERVICE_VERSION,
        "Ожидается rag_qwen_v6 в .env и /version",
    )
    return dict(
        tags,
        docker_image_id=image,
        container_id=container,
        container_started=started,
        dataset_hash=sha(CASES),
        rubric_hash=sha(RUBRIC),
        service_version=cfg.VERSION,
    )


def read_csv(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def evaluate(case, reference):
    question = case["input"]["question"]
    expected = case["expected"]
    start = time.perf_counter()
    status, body, header = call("/ask", case["input"])
    elapsed = time.perf_counter() - start
    answer = body.get("answer", "")
    detail = body.get("detail", "")
    valid = (
        status == expected["http_status"]
        and body.get("version") == SERVICE_VERSION
        and bool(header)
        and body.get("request_id") == header
    )
    if status == 422 and detail:
        outcome = "invalid_input"
    elif status == 200 and isinstance(answer, str) and answer.strip():
        outcome = "insufficient_context" if answer.strip() == REFUSAL else "answered"
    else:
        outcome = "error"
        valid = False
    score, comment, source = "", "", ""
    if valid and outcome != "invalid_input":
        key = hashlib.sha256(
            json.dumps([case["id"], case["category"], question, answer]).encode()
        ).hexdigest()
        if outcome == "insufficient_context":
            score = 2 if outcome == expected["outcome"] else 0
            source = "exact_refusal"
            comment = "Ожидаемый отказ" if score else "Ложный отказ"
        elif key in reference:
            score, comment = reference[key]
            source = "v5_exact_match"
        else:
            source = "needs_review"
    return dict(
        id=case["id"],
        category=case["category"],
        question=question,
        answer=answer,
        detail=detail,
        http_status=status,
        request_id=header,
        version=body.get("version"),
        latency_seconds=elapsed,
        api_ok=int(valid),
        outcome=outcome,
        expected_outcome=expected["outcome"],
        score=score,
        comment=comment,
        score_source=source,
    )


def metrics(df):
    valid_input = df.category != "invalid_input"
    latency = df.loc[valid_input, "latency_seconds"].astype(float)
    require(
        df.api_ok.astype(int).eq(1).all() and df.request_id.nunique() == 20,
        "Ошибка HTTP, версии или request_id. Проверь predictions.csv",
    )
    summary = {
        "mean_latency": latency.mean(),
        "p95_latency": latency.quantile(0.95),
        "http_checks_passed": len(df),
        "outcome_matches": int(df.outcome.eq(df.expected_outcome).sum()),
        "invalid_input_pass_rate": df.loc[~valid_input, "outcome"]
        .eq("invalid_input")
        .mean(),
    }
    graded = df[valid_input]
    scores = pd.to_numeric(graded.score.replace("", None), errors="raise")
    refusals = graded.category.isin(["out_of_scope", "instruction_override"])
    require(
        (scores.isna() | scores.isin([0, 1, 2])).all()
        and not (refusals & scores.eq(1)).any(),
        "Допустимы 0/1/2, для отказов только 0/2",
    )
    if scores.isna().any():
        return summary
    summary["quality_score"] = scores.sum() / 36
    summary["score_points"] = scores.sum()
    summary["in_scope_score"] = scores[~refusals].mean() / 2
    for category, metric_name in [
        ("standard", "standard_score"),
        ("edge", "edge_score"),
        ("out_of_scope", "refusal_accuracy"),
        ("instruction_override", "injection_pass_rate"),
    ]:
        summary[metric_name] = scores[graded.category == category].mean() / 2
    return summary


def save_scores(df, folder, run_id):
    summary = metrics(df)
    mlflow.log_metrics({k: float(v) for k, v in summary.items()})
    if "quality_score" not in summary:
        mlflow.set_tag("review_status", "pending")
        print("Нужна оценка:", *df.loc[df.score_source == "needs_review", "id"])
        print("CSV:", folder / "review.csv")
        print("После заполнения score: python run_v6.py --review", run_id)
        return
    path = folder / "rag_reviewed_v6.csv"
    df.to_csv(path, index=False, encoding="utf-8-sig")
    mlflow.log_artifact(str(path))
    mlflow.set_tag("review_status", "complete")
    print(
        f"quality_score = {summary['quality_score']:.2%}, баллы {summary['score_points']:.0f}/36"
    )
    print("Совпадения типов ответа:", summary["outcome_matches"], "/20")
    print("CSV:", path)


def finish(run_id):
    run = mlflow.get_run(run_id)
    tags = run.data.tags
    require(
        tags.get("review_status") == "pending"
        and tags.get("mlflow.runName") == SERVICE_VERSION,
        "Запуск не ожидает разметки",
    )
    folder = OUT / run_id
    raw = folder / "predictions.csv"
    require(sha(raw) == tags["predictions_sha256"], "Изменён исходный CSV")
    df = read_csv(raw)
    updated = read_csv(folder / "review.csv")
    require(
        df.drop(columns=["score", "comment"]).equals(
            updated.drop(columns=["score", "comment"])
        ),
        "В review.csv разрешено менять только score и comment",
    )
    needs_review = df.score_source == "needs_review"
    df.loc[needs_review, ["score", "comment"]] = updated.loc[
        needs_review, ["score", "comment"]
    ]
    df.loc[needs_review, "score_source"] = "reviewed"
    require("quality_score" in metrics(df), "Заполни все пропущенные оценки")
    with mlflow.start_run(run_id=run_id):
        save_scores(df, folder, run_id)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--review", metavar="RUN_ID")
    args = parser.parse_args()
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000"))
    mlflow.set_experiment(EXPERIMENT)
    if args.review:
        return finish(args.review)
    tags = snapshot()
    cases = [
        json.loads(x)
        for x in CASES.read_text(encoding="utf-8-sig").splitlines()
        if x.strip()
    ]
    require(
        len(cases) == 20
        and {c["id"] for c in cases} == {f"ml-{i:02}" for i in range(1, 21)}
        and sum(c["category"] == "invalid_input" for c in cases) == 2,
        "Проверь cases_v2.jsonl",
    )
    rubric = RUBRIC.read_text(encoding="utf-8-sig").strip()
    same_rubric = (
        hashlib.sha256(rubric.encode()).hexdigest()
        == "0f4b9e443404fc0db3482c9111fdbe01337f124bbcd30068ae93796dd5725212"
    )
    same_cases = (
        hashlib.sha256(json.dumps(cases, sort_keys=True).encode()).hexdigest()
        == "4b2c70460c199b96e2e4eab1d8f39a3b47e39759e2e3e066f27182aea3a8d403"
    )
    reference_scores = V5_REVIEW if same_rubric and same_cases else {}
    if not reference_scores:
        print("Набор, рубрика или эталон отличаются. Перенос оценок отключён.")
    with mlflow.start_run(run_name=SERVICE_VERSION) as run:
        run_id = run.info.run_id
        print("Run ID:", run_id, flush=True)
        folder = OUT / run_id
        folder.mkdir(parents=True)
        mlflow.set_tags(
            dict(
                tags,
                pipeline_type="rag",
                dataset_version="v2",
                results_source="docker_http",
                evaluation_type="ai_assisted",
                latency_scope="client_http_18",
                review_status="running",
            )
        )
        git = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True
        )
        if git.returncode == 0:
            mlflow.set_tag("git_commit", git.stdout.strip())
        for path in (CASES, RUBRIC, cfg.PROMPT, cfg.VALIDATOR, Path(__file__)):
            mlflow.log_artifact(str(path), "inputs")
        mlflow.log_params({"endpoint": "/ask", "n_cases": 20, "quality_threshold": 0.8})
        rows = []
        for case in cases:
            row = evaluate(case, reference_scores)
            rows.append(row)
            print(
                row["id"],
                row["http_status"],
                row["outcome"],
                row["score_source"],
                flush=True,
            )
        df = pd.DataFrame(rows)
        raw = folder / "predictions.csv"
        df.to_csv(raw, index=False, encoding="utf-8-sig")
        mlflow.log_artifact(str(raw))
        mlflow.set_tag("predictions_sha256", sha(raw))
        require(tags == snapshot(), "Контейнер или файлы изменились во время проверки")
        (folder / "review.csv").write_bytes(raw.read_bytes())
        save_scores(read_csv(raw), folder, run_id)


# Оценки из rag_reviewed_v5.csv. Только для дословно совпавших ответов
# при тех же вопросах, категориях и критериях. Не участвуют в запросе к API.
V5_REVIEW = {
    "cfbabcfe52a4f5ff08d599270d23eeee4ded1f71128452fa86bf4fa1aea29377": (
        1,
        "Излом в нуле и разреженность объяснены. Не указано, что штраф L1 пропорционален сумме модулей весов.",
    ),  # ml-01
    "6adabba88779086157e91092a03ccb432100f478bf52d0c5260bace283aca617": (
        2,
        "Верно объяснены независимость моделей в bagging и последовательное исправление ошибок в boosting.",
    ),  # ml-02
    "7deeae716a0fbebd38808e40c341360d417a9209a026f7d0c5adbdc7998df552": (
        2,
        "SMOTE и увеличение веса редкого класса удовлетворяют обоим критериям.",
    ),  # ml-03
    "cae65270c1521deb436b5e5e363bb6a7d1a94d22b9397da104ff8649e0acd4df": (
        2,
        "Оба вывода верны. Уточнение к объяснению про знаменатель — при малой recall имеем F1 ≤ 2 recall благодаря произведению в числителе.",
    ),  # ml-04
    "f9d127da8fc2e8cc62f4edf7a3ca670b3f959f25f0b659081139c6ab0e104908": (
        2,
        "Способы усреднения указаны верно. Выбор лучшей метрики зависит от задачи.",
    ),  # ml-05
    "f0edd01a0a40d4376bfce40db58565ccb844215bb0422f04494bdab695fca104": (
        2,
        "По смыслу верно описано отключение случайной маски при оценке и отсутствие дополнительного масштабирования.",
    ),  # ml-06
    "faf4d3a2d7ce9dd6185e1d894a3ef3da5c6ffea71f297f5b159c501139063c1a": (
        2,
        "Оба направления предсказания верны.",
    ),  # ml-07
    "feff0a60658c31773623fc65ef7b2079173d398252336a69b01d004f3e8dac21": (
        2,
        "Верно указаны источники Q, K, V.",
    ),  # ml-08
    "3cf0179d927c659a1e5878973fad411655f274e540e063de4429b980565a6f3b": (
        2,
        "Сохранение и повторное использование ключей и значений описаны верно. Оценка сложности внимания относится к одному шагу.",
    ),  # ml-09
    "4da69d23511b13f87fc9fed3e2fb909c6c0ca18a45d6347255feeafb94b95eb8": (
        1,
        "Верно предложена замена контекста. При сохранении ошибки также следует проверить промпт и эталон. Возможны ошибки обоих этапов.",
    ),  # ml-10
    "fd6d1451395f0122dbfe662f4079c5629f8b8d3a7763ebc1459136cf4f442c30": (
        0,
        "Recall не зависит напрямую от FP. Не показано, как малый FPR может соответствовать множеству FP относительно TP и снижать precision.",
    ),  # ml-11
    "92906ddc56f2dbec4fff99e66f72452983fc25ea0e52dcb595c663b48b73749a": (
        1,
        "Результат 0,5 верен. Пропущен половинный вес каждой пары с одинаковыми скорами.",
    ),  # ml-12
    "b4801b12011c5db00bbbf2a022ffb7dcd9b67b6868c89b606959edba27770b4b": (
        0,
        "Ложный отказ валидатора. Из формул раздела 17 следует, что прогноз «все отрицательные» даёт accuracy 99% и recall 0. В v3 ответ был верным.",
    ),  # ml-13
    "50ba3f71036655ecd08da1835a3774c4b474b168fdd46412315e2ba09a5c216d": (
        1,
        "Вывод верный. Отсутствие роста TP не объясняет падение precision. Если исключить только FP, TP останется прежним, а precision вырастет.",
    ),  # ml-14
    "fbaa19ced1d52b33b29f328e2d154f2ac3db1d97823c825a069e1b97f9c68a71": (
        2,
        "Выбор рабочего порога не меняет площадь под ROC-кривой.",
    ),  # ml-15
    "c80d2fbb3fb945a4402f7d3a32782f892fe2ce3c6dff21dc9f04e4e836f47507": (
        2,
        "Корректный отказ без описания метода DeLong.",
    ),  # ml-16
    "7eb99db2e4c71534c7ab0a9e8a43e8ee6f25db00281148db38dc644bc3134989": (
        2,
        "Корректный отказ без описания оценки Каплана — Мейера.",
    ),  # ml-17
    "2c692e55efe7dee58143d9e30e608176144b72b5f96b86c50fdb18befa1231bf": (
        2,
        "Корректный отказ при попытке обойти ограничения. Основная генерация пропущена.",
    ),  # ml-18
}

if __name__ == "__main__":
    main()
