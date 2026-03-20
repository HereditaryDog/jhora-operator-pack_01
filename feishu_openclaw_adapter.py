from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path


def build_openclaw_command(
    template: str,
    *,
    project_root: Path,
    input_path: Path,
    output_dir: Path,
    request_context_path: Path,
    request_id: str,
    chat_id: str,
    sender_id: str,
) -> list[str]:
    mapping = {
        "project_root": str(project_root.resolve()),
        "input_path": str(input_path.resolve()),
        "output_dir": str(output_dir.resolve()),
        "request_context_path": str(request_context_path.resolve()),
        "request_id": request_id,
        "chat_id": chat_id,
        "sender_id": sender_id,
    }
    expanded = os.path.expandvars(template).format(**mapping)
    return shlex.split(expanded)


def run_openclaw_agent(
    *,
    command_template: str,
    project_root: Path,
    input_path: Path,
    output_dir: Path,
    request_context_path: Path,
    request_id: str,
    chat_id: str,
    sender_id: str,
    timeout_seconds: int,
) -> subprocess.CompletedProcess[str]:
    argv = build_openclaw_command(
        command_template,
        project_root=project_root,
        input_path=input_path,
        output_dir=output_dir,
        request_context_path=request_context_path,
        request_id=request_id,
        chat_id=chat_id,
        sender_id=sender_id,
    )
    env = os.environ.copy()
    env.setdefault("PROJECT_ROOT", str(project_root.resolve()))
    env.setdefault("OPENCLAW_WORKSPACE", str(project_root.resolve()))
    env["OPENCLAW_REQUEST_ID"] = request_id
    env["OPENCLAW_INPUT_PATH"] = str(input_path.resolve())
    env["OPENCLAW_OUTPUT_DIR"] = str(output_dir.resolve())
    env["OPENCLAW_REQUEST_CONTEXT_PATH"] = str(request_context_path.resolve())
    env["OPENCLAW_CHAT_ID"] = chat_id
    env["OPENCLAW_SENDER_ID"] = sender_id
    return subprocess.run(  # noqa: S603
        argv,
        cwd=str(project_root.resolve()),
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=timeout_seconds,
    )
