"""Запускается из корня проекта. Публикация в CI не выполняется."""

import argparse
import hashlib
import os
from pathlib import Path

from pipeline.quality_gate import check


def report(message):
    print(message, flush=True)
    summary_path = os.getenv("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as file:
            print(message + "\n", file=file)


def verify(filename, expected_pass):
    result = check(Path("examples") / filename, Path("src/eval/cases_v2.jsonl"))
    if filename == "candidate.csv":
        demo_hash = hashlib.sha256(
            Path("examples/test_only.csv").read_bytes()
        ).hexdigest()
        if result["version"] == "test-only" or result["results_sha256"] == demo_hash:
            raise SystemExit("Синтетический пример не подходит для выпуска")
    status = "PASS" if result["passed"] else "BLOCKED"
    report(
        f"**{filename}** — {status}, {result['points']}/36 ({result['quality_score']:.2%})"
    )
    if result["passed"] != expected_pass:
        raise SystemExit(
            "Неожиданный результат проверки. " + " | ".join(result["reasons"])
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", action="store_true")
    if parser.parse_args().candidate:
        verify("candidate.csv", True)
    else:
        report("### Проверка логики Quality Gate на сохранённых примерах")
        demo = verify("test_only.csv", True)
        blocked = verify("rag_v6_reviewed.csv", False)
        if demo["points"] != 29 or blocked["points"] != 27 or not blocked["reasons"]:
            raise SystemExit("Изменились контрольные результаты")
