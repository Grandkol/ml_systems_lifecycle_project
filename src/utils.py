import subprocess
import hashlib
from pathlib import Path
import platform
from importlib.metadata import version


def get_git_commit() -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()

def get_file_hash(file_path: str | Path) -> str:
    with open(file_path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def get_environment_info() -> dict:
    return {
        "python_version": platform.python_version(),
        "torch_version": version("torch"),
        "transformers_version": version("transformers"),
        "mlflow_version": version("mlflow"),
        "pandas_version": version("pandas"),
        "accelerate_version": version("accelerate"),
    }
