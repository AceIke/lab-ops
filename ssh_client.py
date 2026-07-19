import shlex
import subprocess

from config import HOST, USER, SSH_TIMEOUT


def _target() -> str:
    return f"{USER}@{HOST}"


def run_remote(cmd: str, timeout: int = None) -> str:
    """Execute a shell command on the remote host over SSH and return combined stdout.

    Raises RuntimeError with stderr content if the command exits non-zero.
    """
    ssh_cmd = [
        "ssh",
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=10",
        _target(),
        cmd,
    ]
    result = subprocess.run(
        ssh_cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout or SSH_TIMEOUT,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"远程命令失败 (exit {result.returncode}): {cmd}\nstderr: {(result.stderr or '').strip()}"
        )
    return result.stdout


def scp_pull(remote_path: str, local_path: str, timeout: int = None) -> None:
    """Copy a file from the remote host to a local path via scp."""
    scp_cmd = [
        "scp",
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=10",
        f"{_target()}:{shlex.quote(remote_path)}",
        local_path,
    ]
    result = subprocess.run(
        scp_cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout or (SSH_TIMEOUT * 4),
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"scp 拉取失败: {remote_path} -> {local_path}\nstderr: {(result.stderr or '').strip()}"
        )


def scp_push(local_path: str, remote_path: str, timeout: int = None) -> None:
    """Copy a local file to the remote host via scp, creating the remote directory first."""
    remote_dir = remote_path.rsplit("/", 1)[0] or "/"
    run_remote(f"mkdir -p {shlex.quote(remote_dir)}")

    scp_cmd = [
        "scp",
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=10",
        local_path,
        f"{_target()}:{shlex.quote(remote_path)}",
    ]
    result = subprocess.run(
        scp_cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout or (SSH_TIMEOUT * 4),
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"scp 上传失败: {local_path} -> {remote_path}\nstderr: {(result.stderr or '').strip()}"
        )
