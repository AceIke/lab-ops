import re
import shlex

from mcp.server.fastmcp import FastMCP

import job_registry
from config import CONDA_BASE, DEFAULT_MIN_FREE_MB, assert_allowed_path
from gpu import get_gpu_free_mb, parse_gpu_indices
from ssh_client import run_remote, scp_pull, scp_push

mcp = FastMCP("lab-ops")


def _has_session(session_name: str) -> bool:
    out = run_remote(
        f"tmux has-session -t {shlex.quote(session_name)} 2>/dev/null && echo yes || echo no"
    ).strip()
    return out == "yes"


@mcp.tool()
def gpu_status() -> str:
    """查看远程服务器上各 GPU 的显存占用和利用率。"""
    cmd = (
        "nvidia-smi --query-gpu=index,name,memory.used,memory.total,utilization.gpu "
        "--format=csv"
    )
    return run_remote(cmd)


@mcp.tool()
def list_jobs() -> str:
    """列出远程服务器上当前活跃的 tmux 训练任务 session。"""
    return run_remote("tmux list-sessions 2>/dev/null || echo '(no active sessions)'")


@mcp.tool()
def submit_job(
    session_name: str,
    workdir: str,
    command: str,
    conda_env: str,
    min_free_mb: int = None,
    force: bool = False,
) -> str:
    """在远程服务器上新建一个 tmux session 后台运行训练/评估命令。

    提交前会自动检查 command 里 CUDA_VISIBLE_DEVICES 指定的 GPU 剩余显存，
    低于 min_free_mb 会拒绝提交（除非 force=True）。

    Args:
        session_name: tmux session 名称，同时作为任务标识
        workdir: 命令的工作目录，必须在配置的白名单目录下
        command: 要执行的实际命令（如 torchrun ... train_sod_1.py ...）
        conda_env: 要激活的 conda 环境名（如 Submit / opseg / lidar）
        min_free_mb: 提交前要求目标 GPU 至少剩余的显存（MiB），默认取配置里的 default_min_free_mb
        force: 跳过显存检查，强制提交
    """
    assert_allowed_path(workdir)

    if _has_session(session_name):
        raise ValueError(f"session '{session_name}' 已存在，请换一个名字或先 kill_job")

    gpu_indices = parse_gpu_indices(command)
    if gpu_indices and not force:
        threshold = min_free_mb if min_free_mb is not None else DEFAULT_MIN_FREE_MB
        free_by_index = get_gpu_free_mb()
        low = {i: free_by_index.get(i) for i in gpu_indices if free_by_index.get(i, 0) < threshold}
        if low:
            raise ValueError(
                f"目标 GPU 剩余显存不足 {threshold} MiB: {low}（当前全部 GPU 剩余: {free_by_index}）。"
                f"若确认要跑，请设置 force=True。"
            )

    log_path = f"{workdir.rstrip('/')}/logs/{session_name}.log"
    conda_sh = f"{CONDA_BASE}/etc/profile.d/conda.sh"
    inner = (
        f"cd {shlex.quote(workdir)} && mkdir -p {shlex.quote(workdir)}/logs && "
        f"source {shlex.quote(conda_sh)} && conda activate {shlex.quote(conda_env)} && "
        f"( ( {command} ); echo {job_registry.EXIT_MARKER_PREFIX}$? ) 2>&1 | tee {shlex.quote(log_path)}"
    )
    remote_cmd = (
        f"tmux new-session -d -s {shlex.quote(session_name)} "
        f"{shlex.quote('bash -c ' + shlex.quote(inner))}"
    )
    run_remote(remote_cmd)

    job_registry.record_job(session_name, workdir, log_path, command, conda_env, gpu_indices)
    return f"已提交任务 session='{session_name}'，日志路径: {log_path}"


@mcp.tool()
def kill_job(session_name: str) -> str:
    """终止远程服务器上指定名称的 tmux 训练任务 session。"""
    if not _has_session(session_name):
        raise ValueError(f"session '{session_name}' 不存在")
    run_remote(f"tmux kill-session -t {shlex.quote(session_name)}")
    return f"已终止 session '{session_name}'"


@mcp.tool()
def job_status(session_name: str, log_lines: int = 20) -> str:
    """查看通过 submit_job 提交的任务当前状态（运行中/已完成/失败/未知），并附最后几行日志。

    Args:
        session_name: submit_job 时用的 session 名称
        log_lines: 附带展示的日志最后行数
    """
    info = job_registry.get_job(session_name)
    if info is None:
        raise ValueError(f"没有找到 session '{session_name}' 的提交记录（可能不是通过 submit_job 提交的）")

    log_path = info["log_path"]
    try:
        tail = run_remote(f"tail -n {int(log_lines)} {shlex.quote(log_path)}")
    except RuntimeError:
        tail = "(日志文件尚未生成，任务可能刚提交、还在激活 conda 环境)"

    if _has_session(session_name):
        status = "running"
        exit_code = None
    else:
        m = re.search(rf"{re.escape(job_registry.EXIT_MARKER_PREFIX)}(-?\d+)", tail)
        if m:
            exit_code = int(m.group(1))
            status = "completed" if exit_code == 0 else "failed"
        else:
            exit_code = None
            status = "unknown (session 已结束但日志里没找到退出码标记，可能被外部 kill 或异常终止)"

    return (
        f"session: {session_name}\n"
        f"status: {status}\n"
        f"exit_code: {exit_code}\n"
        f"workdir: {info['workdir']}\n"
        f"conda_env: {info['conda_env']}\n"
        f"gpu_indices: {info['gpu_indices']}\n"
        f"submitted_at: {info['submitted_at']}\n"
        f"log_path: {log_path}\n"
        f"--- last {log_lines} lines ---\n{tail}"
    )


@mcp.tool()
def tail_log(log_path: str, lines: int = 100) -> str:
    """查看远程日志文件的最后 N 行（默认 100 行）。log_path 建议使用 submit_job 返回的日志路径。"""
    assert_allowed_path(log_path)
    return run_remote(f"tail -n {int(lines)} {shlex.quote(log_path)}")


@mcp.tool()
def list_remote_files(remote_dir: str) -> str:
    """列出远程目录下的文件，按修改时间排序（可用于 checkpoint、推理结果图片等任意文件）。"""
    assert_allowed_path(remote_dir)
    return run_remote(f"ls -lht {shlex.quote(remote_dir)}")


@mcp.tool()
def download_file(remote_path: str, local_path: str) -> str:
    """把远程服务器上的文件（如 checkpoint、推理结果图片）拉取到本地指定路径。"""
    assert_allowed_path(remote_path)
    scp_pull(remote_path, local_path)
    return f"已下载 {remote_path} -> {local_path}"


@mcp.tool()
def upload_file(local_path: str, remote_path: str) -> str:
    """把本地文件上传到远程服务器指定路径（远程目录不存在会自动创建）。"""
    assert_allowed_path(remote_path)
    scp_push(local_path, remote_path)
    return f"已上传 {local_path} -> {remote_path}"


if __name__ == "__main__":
    mcp.run()
