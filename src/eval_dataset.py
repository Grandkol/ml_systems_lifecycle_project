import json
from pathlib import Path


def load_eval_dataset(path: str | Path) -> list[dict]:
    with open(path, encoding="utf-8-sig") as file:
        return [json.loads(line) for line in file if line.strip()]