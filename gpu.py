import re

from ssh_client import run_remote

_CUDA_VISIBLE_RE = re.compile(r"CUDA_VISIBLE_DEVICES=([\d,]+)")


def parse_gpu_indices(command: str) -> list:
    """Extract GPU indices from a CUDA_VISIBLE_DEVICES=... prefix in the command, if present."""
    m = _CUDA_VISIBLE_RE.search(command)
    if not m:
        return []
    return [int(x) for x in m.group(1).split(",") if x != ""]


def get_gpu_free_mb() -> dict:
    """Query free memory (MiB) per GPU index on the remote host."""
    out = run_remote("nvidia-smi --query-gpu=index,memory.free --format=csv,noheader,nounits")
    free_by_index = {}
    for line in out.strip().splitlines():
        idx_str, free_str = line.split(",")
        free_by_index[int(idx_str.strip())] = int(free_str.strip())
    return free_by_index
