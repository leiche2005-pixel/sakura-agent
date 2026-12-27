import json
import sys

from langchain.agents.middleware import AgentMiddleware, ToolCallRequest
from langchain.messages import ToolMessage

MUTATIONS = {
    "write_file", "edit_file", "delete", "save_note", "delete_note",
    "remember_preference", "forget_preference",
}


def approve(name: str, args: dict) -> bool:
    if not sys.stdin.isatty():
        return False
    try:
        print(f"\n{name} {json.dumps(args, ensure_ascii=False)!r}")
        return input("确认执行以上变更？[y/N] ").strip().lower() in {"y", "yes"}
    except EOFError:
        return False


class ConfirmChanges(AgentMiddleware):
    def __init__(self, ask=None):
        super().__init__()
        self.ask = ask

    async def awrap_tool_call(self, request: ToolCallRequest, handler):
        call = request.tool_call
        name = call["name"]
        if name not in MUTATIONS:
            return await handler(request)
        allowed = await self.ask(name, call["args"]) if self.ask else approve(name, call["args"])
        if not allowed:
            return ToolMessage(
                content="用户未确认变更，请停止该操作，不要通过其他工具重试。",
                name=name, tool_call_id=call["id"], status="error",
            )
        return await handler(request)
