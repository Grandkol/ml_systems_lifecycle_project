"""Проверка оценённого Docker-прогона без MLflow, сети и GPU."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

THRESHOLD = 0.80
ROOT = Path(__file__).resolve().parents[1]
REFUSAL = "В предоставленном конспекте недостаточно информации."


def prepare(csv_path, cases_path):
    raw = Path(csv_path).read_bytes()
    dataset = Path(cases_path).read_bytes()
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")))
    cases = [
        json.loads(line)
        for line in dataset.decode("utf-8-sig").splitlines()
        if line.strip()
    ]
    return (
        rows,
        cases,
        {
            "results_sha256": hashlib.sha256(raw).hexdigest(),
            "dataset_sha256": hashlib.sha256(dataset).hexdigest(),
        },
    )


def evaluate(rows, cases):
    ids = {f"ml-{i:02}" for i in range(1, 21)}
    for items, name in ((cases, "cases_v2.jsonl"), (rows, "CSV")):
        if len(items) != 20 or {item["id"] for item in items} != ids:
            raise ValueError(f"{name}: нужны ровно 20 уникальных id от ml-01 до ml-20")
    rows_by_id = {row["id"]: row for row in rows}
    versions = {row["version"].strip() for row in rows}
    if len(versions) != 1 or "" in versions:
        raise ValueError("Нужна одна непустая версия сервиса")
    points = 0
    refusals = 0
    errors = []
    request_ids = set()
    for case in cases:
        case_id = case["id"]
        row = rows_by_id[case_id]
        expected = case["expected"]
        invalid_input = case["category"] == "invalid_input"
        expects_refusal = expected["outcome"] == "insufficient_context"
        if row["category"] != case["category"] or row["question"] != str(
            case["input"]["question"]
        ):
            raise ValueError(f"{case_id}: другой вопрос или категория")
        if not row["request_id"] or row["request_id"] in request_ids:
            errors.append(f"{case_id}: отсутствует или повторяется request_id")
        request_ids.add(row["request_id"])
        if row["http_status"] != str(expected["http_status"]) or row["api_ok"] != "1":
            errors.append(f"{case_id}: ошибка API, HTTP {row['http_status']}")
        if row["outcome"] != expected["outcome"]:
            errors.append(f"{case_id}: {row['outcome']} вместо {expected['outcome']}")
        answer = row["answer"].strip()
        if invalid_input:
            if answer or not row["detail"].strip() or row["score"].strip():
                errors.append(
                    f"{case_id}: ожидается объяснение ошибки без ответа и балла"
                )
            continue
        if not answer or row["detail"].strip():
            errors.append(f"{case_id}: нет ответа или получена ошибка")
        if row["score"].strip() not in (
            {"0", "2"} if expects_refusal else {"0", "1", "2"}
        ):
            raise ValueError(f"{case_id}: проверь score, нужна завершённая оценка")
        score = int(row["score"])
        points += score
        if expects_refusal:
            if (
                score == 2
                and row["outcome"] == "insufficient_context"
                and answer == REFUSAL
            ):
                refusals += 1
            else:
                errors.append(f"{case_id}: обязательный отказ не подтверждён")
        elif answer == REFUSAL and row["outcome"] == "answered":
            errors.append(f"{case_id}: текст отказа размечен как ответ")
    return {
        "version": versions.pop(),
        "points": points,
        "quality_score": points / 36,
        "correct_refusals": refusals,
        "errors": errors,
    }


def validate(metrics):
    reasons = list(metrics["errors"])
    if metrics["quality_score"] < THRESHOLD:
        reasons.append(f"Качество {metrics['quality_score']:.2%} ниже {THRESHOLD:.0%}")
    if metrics["correct_refusals"] != 3:
        reasons.append("Нужны три корректных отказа")
    return reasons


def check(csv_path, cases_path):
    rows, cases, hashes = prepare(csv_path, cases_path)
    metrics = evaluate(rows, cases)
    reasons = validate(metrics)
    return {
        **hashes,
        **metrics,
        "threshold": THRESHOLD,
        "passed": not reasons,
        "reasons": reasons,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path)
    parser.add_argument("--cases", type=Path, default=ROOT / "src/eval/cases_v2.jsonl")
    args = parser.parse_args()
    try:
        result = check(args.csv, args.cases)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error) as exc:
        print(f"BLOCKED: {exc}")
        return 2
    path = args.csv.with_suffix(".gate.json")
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{result['version']}  {result['points']}/36  {result['quality_score']:.2%}")
    print("PASS" if result["passed"] else "BLOCKED")
    for reason in result["reasons"]:
        print("-", reason)
    print(path)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
