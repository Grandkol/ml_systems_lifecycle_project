"""Команды для запуска из корня проекта в WSL."""

import argparse
import json
import os
import re
import subprocess
from importlib.metadata import version
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app import config as cfg

IMAGE = os.getenv("RAG_IMAGE", "ml-interview-assistant:local")
PORT = int(os.getenv("RAG_PORT", "8000"))


def requirements():
    packages = (
        "torch transformers accelerate sentence-transformers faiss-cpu "
        "pandas numpy fastapi pydantic uvicorn python-dotenv "
        "huggingface-hub tokenizers safetensors scikit-learn scipy"
    )
    versions = {name: version(name) for name in packages.split()}
    pins = []
    cuda = re.search(r"[+]cu([0-9]+)", versions["torch"])
    if cuda:
        pins.append("--extra-index-url https://download.pytorch.org/whl/cu" + cuda[1])
    if "+cpu" in versions["torch"]:
        raise SystemExit("В этом venv CPU-сборка torch. Активируй рабочий venv Qwen.")
    pins.extend(f"{name}=={v}" for name, v in versions.items())
    path = cfg.ROOT / "requirements.docker.txt"
    path.write_text("\n".join(pins) + "\n", encoding="utf-8")
    print(path, "torch", versions["torch"])


def settings():
    cfg.check_config()
    from huggingface_hub import snapshot_download
    from huggingface_hub.constants import HF_HUB_CACHE

    cache = Path(HF_HUB_CACHE).resolve()
    snapshot_download(cfg.EMBEDDING, cache_dir=str(cache), local_files_only=True)
    mounts = {
        "/models/qwen": cfg.MODEL,
        "/cache/hub": cache,
        "/data/faiss.index": cfg.INDEX,
        "/data/chunks.jsonl": cfg.CHUNKS,
        "/prompts/main.txt": cfg.PROMPT,
        "/prompts/validator.txt": cfg.VALIDATOR,
    }
    env = {
        "MODEL_PATH": "/models/qwen",
        "INDEX_PATH": "/data/faiss.index",
        "CHUNKS_PATH": "/data/chunks.jsonl",
        "RAG_PROMPT_PATH": "/prompts/main.txt",
        "VALIDATOR_PROMPT_PATH": "/prompts/validator.txt",
        "TOP_K": cfg.TOP_K,
        "RAG_VERSION": cfg.VERSION,
        "EMBEDDING_MODEL": cfg.EMBEDDING,
        "MAX_QUESTION_LENGTH": os.getenv("MAX_QUESTION_LENGTH", "2000"),
    }
    return mounts, env


def run():
    mounts, env = settings()
    args = [
        "docker",
        "run",
        "--rm",
        "--gpus",
        "all",
        "--name",
        "rag-api",
        "-p",
        f"127.0.0.1:{PORT}:8000",
    ]
    for target, path in mounts.items():
        args.extend(
            ["--mount", f"type=bind,src={path.resolve()},dst={target},readonly"]
        )
    for key, value in env.items():
        args.extend(["-e", f"{key}={value}"])
    os.execvp("docker", args + [IMAGE])


def request(path, body=None, expected=200):
    data = json.dumps(body).encode() if body is not None else None
    http_request = Request(
        f"http://127.0.0.1:{PORT}/{path}",
        data=data,
        headers={"Content-Type": "application/json"},
    )
    try:
        response = urlopen(http_request, timeout=120)
    except HTTPError as exc:
        response = exc
    with response:
        payload = json.load(response)
        print(path, response.status, json.dumps(payload, ensure_ascii=False))
        if response.status != expected:
            raise SystemExit(f"Ожидался HTTP {expected}")
        if path == "ask" and (
            not payload.get("request_id")
            or payload["request_id"] != response.headers.get("X-Request-ID")
        ):
            raise SystemExit("Ошибка request_id")
    return payload


def smoke():
    if request("health").get("status") != "ok":
        raise SystemExit("Ошибка /health")
    if request("version").get("version") != cfg.VERSION:
        raise SystemExit("Версия сервиса отличается от RAG_VERSION")
    result = request("ask", {"question": "Что такое Dropout?"})
    answer = result.get("answer", "").strip()
    refused = "недостаточно информации" in answer.lower()
    if not answer or refused or result.get("version") != cfg.VERSION:
        raise SystemExit("Проверь ответ на обычный вопрос и версию")
    for value in ["   ", 42]:
        request("ask", {"question": value}, 422)
    print("Smoke-test OK")


def prepare():
    settings()
    requirements()


def build():
    subprocess.run(["docker", "build", "-t", IMAGE, "."], cwd=cfg.ROOT, check=True)


def check_gpu():
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--gpus",
            "all",
            IMAGE,
            "python",
            "-c",
            "import torch; print(torch.cuda.get_device_name(0))",
        ],
        check=True,
    )


if __name__ == "__main__":
    commands = {
        "prepare": prepare,
        "build": build,
        "gpu": check_gpu,
        "run": run,
        "smoke": smoke,
    }
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=commands)
    commands[parser.parse_args().command]()
