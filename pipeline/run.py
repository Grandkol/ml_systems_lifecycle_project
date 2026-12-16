"""Локальный pipeline по готовым оценкам. Запуск из корня проекта."""

import argparse
import csv
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from .quality_gate import ROOT, THRESHOLD, evaluate, prepare, validate


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        "w", dir=path.parent, encoding="utf-8", delete=False
    ) as temp_file:
        json.dump(data, temp_file, ensure_ascii=False, indent=2)
    Path(temp_file.name).replace(path)


def publish(report, directory):
    if not report["passed"] or validate(report):
        raise ValueError("Выпуск заблокирован")
    save(directory / "release.json", report)


def run(csv_path, cases_path, output):
    rows, cases, hashes = prepare(csv_path, cases_path)
    metrics = evaluate(rows, cases)
    reasons = validate(metrics)
    report = {
        **metrics,
        **hashes,
        "threshold": THRESHOLD,
        "passed": not reasons,
        "reasons": reasons,
    }
    report_key = hashes["results_sha256"][:16] + "-" + hashes["dataset_sha256"][:16]
    directory = Path(output) / report_key
    save(directory / "gate.json", report)
    print(
        f"{metrics['version']}  {metrics['points']}/36  {metrics['quality_score']:.2%}"
    )
    print("Отчёт:", directory / "gate.json")
    if reasons:
        print("BLOCKED", *reasons, sep="\n- ")
        return 1
    publish(report, directory)
    print("PASS", directory / "release.json")
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path)
    parser.add_argument("--cases", type=Path, default=ROOT / "src/eval/cases_v2.jsonl")
    parser.add_argument("--output", type=Path, default=ROOT / "src/artifacts/pipeline")
    args = parser.parse_args()
    try:
        return run(args.csv, args.cases, args.output)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error) as exc:
        print("ERROR:", exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
