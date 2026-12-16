import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline.quality_gate import REFUSAL, ROOT
from pipeline.run import run


class TestPipeline(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.cases = ROOT / "src/eval/cases_v2.jsonl"
        self.rows = []
        # Первые семь ответов получают по одному баллу, чтобы итог был ровно 29.
        for line in self.cases.read_text(encoding="utf-8-sig").splitlines():
            if not line.strip():
                continue
            case = json.loads(line)
            expected = case["expected"]
            invalid = case["category"] == "invalid_input"
            refuse = expected["outcome"] == "insufficient_context"
            answer = REFUSAL if refuse else "Пример"
            score = 1 if int(case["id"][-2:]) <= 7 else 2
            self.rows.append(
                dict(
                    id=case["id"],
                    category=case["category"],
                    version="test-only",
                    question=str(case["input"]["question"]),
                    request_id=case["id"],
                    http_status=expected["http_status"],
                    api_ok=1,
                    outcome=expected["outcome"],
                    detail="Ошибка ввода" if invalid else "",
                    answer="" if invalid else answer,
                    score="" if invalid else score,
                )
            )
        self.by_id = {row["id"]: row for row in self.rows}

    def execute(self):
        path = self.root / "test.csv"
        with path.open("w", newline="", encoding="utf-8") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=self.rows[0])
            writer.writeheader()
            writer.writerows(self.rows)
        return run(path, self.cases, self.root)

    def test_pass_and_repeat(self):
        self.assertEqual(self.execute(), 0)
        files = list(self.root.glob("*/release.json"))
        self.assertEqual(len(files), 1)
        before = files[0].read_bytes()
        self.assertEqual(json.loads(before)["points"], 29)
        self.assertEqual(self.execute(), 0)
        self.assertEqual(list(self.root.glob("*/release.json")), files)
        self.assertEqual(files[0].read_bytes(), before)

    def test_block_28(self):
        self.by_id["ml-08"]["score"] = 1
        self.assertEqual(self.execute(), 1)
        self.assertFalse(list(self.root.glob("*/release.json")))

    def test_wrong_outcome_above_threshold(self):
        self.by_id["ml-01"]["score"] = 2
        self.by_id["ml-13"].update(
            outcome="insufficient_context", answer=REFUSAL, score=0
        )
        self.by_id["ml-02"]["score"] = 2
        self.assertEqual(self.execute(), 1)
        self.assertFalse(list(self.root.glob("*/release.json")))

    def test_http_failure(self):
        self.by_id["ml-19"]["http_status"] = 500
        self.assertEqual(self.execute(), 1)
        self.assertFalse(list(self.root.glob("*/release.json")))
