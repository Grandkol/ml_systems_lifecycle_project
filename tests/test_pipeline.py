import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline.quality_gate import ROOT, REFUSAL
from pipeline.run import run


class TestPipeline(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cases = ROOT / "src/eval/cases_v2.jsonl"
        self.rows = []
        # Синтетические данные для проверки логики. Не оценка модели.
        for line in self.cases.read_text(encoding="utf-8-sig").splitlines():
            if not line.strip():
                continue
            c = json.loads(line)
            e = c["expected"]
            invalid = c["category"] == "invalid_input"
            refuse = e["outcome"] == "insufficient_context"
            self.rows.append(dict(id=c["id"], category=c["category"], version="test-only",
                                  question=str(c["input"]["question"]), request_id=c["id"],
                                  http_status=e["http_status"], api_ok=1, outcome=e["outcome"],
                                  detail="Ошибка ввода" if invalid else "",
                                  answer="" if invalid else REFUSAL if refuse else "Пример",
                                  score="" if invalid else 1 if int(c["id"][-2:]) <= 7 else 2))
        self.by_id = {r["id"]: r for r in self.rows}

    def execute(self):
        path = self.root / "test.csv"
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=self.rows[0])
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
        self.by_id["ml-13"].update(outcome="insufficient_context", answer=REFUSAL, score=0)
        self.by_id["ml-02"]["score"] = 2
        self.assertEqual(self.execute(), 1)
        self.assertFalse(list(self.root.glob("*/release.json")))

    def test_http_failure(self):
        self.by_id["ml-19"]["http_status"] = 500
        self.assertEqual(self.execute(), 1)
        self.assertFalse(list(self.root.glob("*/release.json")))
