"""Сводка POST /ask из docker logs или из сохранённого CSV прогона."""

import argparse
import csv
import json
import math
import statistics
import subprocess
from collections import Counter
from pathlib import Path


def docker_rows():
    result = subprocess.run(
        ["docker", "logs", "--tail", "5000", "rag-api"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if result.returncode:
        raise SystemExit(
            "Не удалось прочитать rag-api. Проверь docker ps или укажи --csv."
        )
    for line in result.stdout.splitlines():
        try:
            row = json.loads(line[line.index("{") :])
        except ValueError:
            continue
        if (
            isinstance(row, dict)
            and row.get("route") == "/ask"
            and row.get("method") == "POST"
        ):
            yield row


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as csv_file:
        for row in csv.DictReader(csv_file):
            yield dict(
                request_id=row["request_id"],
                version=row["version"],
                status=int(row["http_status"]),
                duration_ms=float(row["latency_seconds"]) * 1000,
            )


def summary(rows, source):
    if not rows:
        raise SystemExit("Нет POST /ask. Выполни python docker_rag.py smoke и повтори.")
    version = rows[-1]["version"]
    rows = [row for row in rows if row["version"] == version][-100:]
    counts = Counter(int(row["status"]) for row in rows)
    successful_times = [
        float(row["duration_ms"]) / 1000
        for row in rows
        if 200 <= int(row["status"]) < 300
    ]
    if any(not math.isfinite(seconds) or seconds < 0 for seconds in successful_times):
        raise ValueError("Некорректная длительность")
    p95 = next(iter(successful_times), None)
    if len(successful_times) > 1:
        p95 = statistics.quantiles(successful_times, n=100, method="inclusive")[94]
    errors = sum(n for code, n in counts.items() if 500 <= code < 600)
    alerts = []
    if errors:
        alerts.append("Проверить ошибки 5xx по request_id")
    if len(successful_times) >= 20 and p95 > 10:
        alerts.append("p95 выше 10 секунд")
    fields = ("request_id", "version", "status", "duration_ms")
    examples = [{field: row[field] for field in fields} for row in rows[-5:]]
    return dict(
        source=source,
        version=version,
        route="POST /ask",
        requests=len(rows),
        status_counts=dict(counts),
        errors_5xx=errors,
        rate_5xx=round(errors / len(rows), 4),
        mean_2xx_seconds=round(statistics.mean(successful_times), 3)
        if successful_times
        else None,
        p95_2xx_seconds=round(p95, 3) if p95 is not None else None,
        alerts=alerts,
        examples=examples,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    source = "client_csv" if args.csv else "server_logs"
    rows = csv_rows(args.csv) if args.csv else docker_rows()
    report = summary(list(rows), source)
    path = Path("src/artifacts/monitoring") / (source + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    path.write_text(text + "\n", encoding="utf-8")
    print(text)
    print(path)
