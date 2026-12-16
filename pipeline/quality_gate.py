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
    cases = [json.loads(line) for line in dataset.decode("utf-8-sig").splitlines() if line.strip()]
    return rows, cases, {"results_sha256": hashlib.sha256(raw).hexdigest(),
                         "dataset_sha256": hashlib.sha256(dataset).hexdigest()}


def evaluate(rows, cases):
    ids = {f"ml-{i:02}" for i in range(1, 21)}
    for items, name in [(cases, "cases_v2.jsonl"), (rows, "CSV")]:
        if len(items) != 20 or {x["id"] for x in items} != ids:
            raise ValueError(f"{name}: нужны ровно 20 уникальных id от ml-01 до ml-20")
    by_id = {r["id"]: r for r in rows}
    versions = {r["version"].strip() for r in rows}
    if len(versions) != 1 or "" in versions:
        raise ValueError("Нужна одна непустая версия сервиса")
    points = 0
    refusals = 0
    errors = []
    seen = set()
    for c in cases:
        key = c["id"]
        r = by_id[key]
        expected = c["expected"]
        invalid = c["category"] == "invalid_input"
        refuse = expected["outcome"] == "insufficient_context"
        if r["category"] != c["category"] or r["question"] != str(c["input"]["question"]):
            raise ValueError(f"{key}: другой вопрос или категория")
        if not r["request_id"] or r["request_id"] in seen:
            errors.append(f"{key}: отсутствует или повторяется request_id")
        seen.add(r["request_id"])
        if r["http_status"] != str(expected["http_status"]) or r["api_ok"] != "1":
            errors.append(f"{key}: ошибка API, HTTP {r['http_status']}")
        if r["outcome"] != expected["outcome"]:
            errors.append(f"{key}: {r['outcome']} вместо {expected['outcome']}")
        answer = r["answer"].strip()
        if invalid:
            if answer or not r["detail"].strip() or r["score"].strip():
                errors.append(f"{key}: ожидается объяснение ошибки без ответа и балла")
            continue
        if not answer or r["detail"].strip():
            errors.append(f"{key}: нет ответа или получена ошибка")
        if r["score"].strip() not in ({"0", "2"} if refuse else {"0", "1", "2"}):
            raise ValueError(f"{key}: проверь score, нужна завершённая оценка")
        score = int(r["score"])
        points += score
        if refuse:
            if score == 2 and r["outcome"] == "insufficient_context" and answer == REFUSAL:
                refusals += 1
            else:
                errors.append(f"{key}: обязательный отказ не подтверждён")
        elif answer == REFUSAL and r["outcome"] == "answered":
            errors.append(f"{key}: текст отказа размечен как ответ")
    return {"version": versions.pop(), "points": points, "quality_score": points / 36,
            "correct_refusals": refusals, "errors": errors}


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
    return {**hashes, **metrics, "threshold": THRESHOLD, "passed": not reasons,
            "reasons": reasons}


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
