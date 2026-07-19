import json
import os
from datetime import datetime

_REGISTRY_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs_state.json")

EXIT_MARKER_PREFIX = "___LABOPS_EXIT_CODE___:"


def _load() -> dict:
    if not os.path.exists(_REGISTRY_PATH):
        return {}
    with open(_REGISTRY_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _save(data: dict) -> None:
    with open(_REGISTRY_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def record_job(session_name: str, workdir: str, log_path: str, command: str,
               conda_env: str, gpu_indices: list) -> None:
    data = _load()
    data[session_name] = {
        "workdir": workdir,
        "log_path": log_path,
        "command": command,
        "conda_env": conda_env,
        "gpu_indices": gpu_indices,
        "submitted_at": datetime.now().isoformat(timespec="seconds"),
    }
    _save(data)


def get_job(session_name: str) -> dict | None:
    return _load().get(session_name)
