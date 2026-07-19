import json
import os

_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
    _cfg = json.load(f)

HOST = _cfg["host"]
USER = _cfg["user"]
CONDA_BASE = _cfg["conda_base"]
SSH_TIMEOUT = _cfg.get("ssh_timeout", 15)
DEFAULT_MIN_FREE_MB = _cfg.get("default_min_free_mb", 2048)
REMOTE_BASE_DIRS = _cfg.get("remote_base_dirs", [])


def assert_allowed_path(path: str) -> None:
    normalized = path.rstrip("/")
    for base in REMOTE_BASE_DIRS:
        base_normalized = base.rstrip("/")
        if normalized == base_normalized or normalized.startswith(base_normalized + "/"):
            return
    raise ValueError(
        f"路径 {path} 不在允许的白名单目录内: {REMOTE_BASE_DIRS}"
    )
