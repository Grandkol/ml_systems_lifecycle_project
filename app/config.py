import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def project_path(key, default):
    return ROOT / Path(os.getenv(key, default)).expanduser()


MODEL = project_path("MODEL_PATH", "models/qwen3-8b")
INDEX = project_path("INDEX_PATH", "src/data/processed/faiss.index")
CHUNKS = project_path("CHUNKS_PATH", "src/data/processed/chunks.jsonl")
PROMPT = project_path("RAG_PROMPT_PATH", "src/prompts/rag_release.txt")
VALIDATOR = project_path("VALIDATOR_PROMPT_PATH", "src/prompts/validator_release.txt")
EMBEDDING = os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-small")
TOP_K = int(os.getenv("TOP_K", "4"))
VERSION = os.getenv("RAG_VERSION", "local-dev")


def check_config():
    required_files = (MODEL / "config.json", INDEX, CHUNKS, PROMPT, VALIDATOR)
    missing = [path for path in required_files if not path.is_file()]
    if missing:
        raise FileNotFoundError("Не найдены файлы:\n" + "\n".join(map(str, missing)))
    if TOP_K < 1 or not VERSION.strip():
        raise ValueError("Проверь TOP_K и RAG_VERSION")
    for path in (PROMPT, VALIDATOR):
        if "{context}" not in path.read_text(encoding="utf-8"):
            raise ValueError(f"В {path} отсутствует {{context}}")


if __name__ == "__main__":
    check_config()
    print(f"Файлы найдены. Версия {VERSION}, top_k={TOP_K}, модель {MODEL}")
