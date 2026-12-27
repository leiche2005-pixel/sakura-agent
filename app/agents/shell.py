"""One official Bash tool session per interactive chat, across agent invocations."""

import asyncio
import os
import sys
from pathlib import Path

from langchain.agents.middleware import HostExecutionPolicy, ShellToolMiddleware, ToolCallRequest
from langchain.messages import ToolMessage

from .data.memory_sqlite import load_directory, save_directory


def confirm(command: str, cwd: Path) -> bool:
    if not sys.stdin.isatty():
        return False
    try:
        print(f"\n本机 Bash · {str(cwd)!r}\n命令 {command!r}")
        return input("允许执行并将输出交给模型？[y/N] ").strip().lower() in {"y", "yes"}
    except EOFError:
        return False


class ChatShell(ShellToolMiddleware):
    def __init__(self, saver, thread_id: str, workspace: Path, cwd: Path):
        super().__init__(
            workspace_root=cwd,
            shell_command=("/bin/bash", "--noprofile", "--norc"),
            execution_policy=HostExecutionPolicy(
                command_timeout=30, termination_timeout=2, max_output_bytes=16384,
            ),
            env={k: os.environ[k] for k in ("PATH", "HOME", "LANG", "TMPDIR") if k in os.environ},
        )
        self.saver = saver
        self.thread_id = thread_id
        self.workspace = workspace
        self.cwd = cwd
        self._session_state = None
        self._lock = asyncio.Lock()
        self.ask = None

    @classmethod
    async def open(cls, saver, thread_id: str, workspace: Path):
        workspace.mkdir(parents=True, exist_ok=True)
        workspace = workspace.resolve()
        cwd = await load_directory(saver, thread_id, workspace)
        return cls(saver, thread_id, workspace, cwd)

    def before_agent(self, state, runtime):
        # LangChain excludes these live resources from the SQLite checkpoint.
        if self._session_state is None:
            self._session_state = super().before_agent(state, runtime)
        return self._session_state

    def after_agent(self, state, runtime):
        # A CLI turn ends here. Release the actual process only when the CLI exits.
        pass

    def close(self):
        if self._session_state is not None:
            session = self._session_state["shell_session_resources"].session
            # LangChain 1.4.7 stops Bash but drops its stdout/stderr handles.
            process = getattr(session, "_process", None)
            super().after_agent(self._session_state, None)
            self._session_state = None
            if process:
                for name, stream in (("_stdout_thread", process.stdout), ("_stderr_thread", process.stderr)):
                    reader = getattr(session, name, None)
                    if reader:
                        reader.join(timeout=0.2)
                        if not reader.is_alive():
                            stream.close()

    async def awrap_tool_call(self, request: ToolCallRequest, handler):
        call = request.tool_call
        if call["name"] != "shell":
            return await handler(request)

        args = call["args"]
        command = args.get("command", "")
        if args.get("restart") is True:
            command = "重启 Bash"
        async with self._lock:
            if self.ask:
                allowed = await self.ask("shell", {"cwd": str(self.cwd), **args})
            else:
                allowed = confirm(command, self.cwd)
            if not allowed:
                return ToolMessage(
                    content="用户未批准执行。不要自动重试。", name="shell",
                    tool_call_id=call["id"], status="error",
                )
            result = await handler(request)
            # Query the running Bash process, including after a timeout or restart.
            session = self._session_state["shell_session_resources"].session
            pwd = await asyncio.to_thread(session.execute, "builtin pwd -P", timeout=2)
            if pwd.exit_code == 0 and pwd.output.startswith("/"):
                self.cwd = Path(pwd.output.removesuffix("\n"))
                relative = Path(".")
                if self.cwd.is_relative_to(self.workspace):
                    relative = self.cwd.relative_to(self.workspace)
                await save_directory(self.saver, self.thread_id, relative)
            return result
