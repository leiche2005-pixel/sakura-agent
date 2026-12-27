import argparse
import asyncio
import os
import re
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from langchain.agents.middleware import ModelRequest, ModelResponse, wrap_model_call
from langchain.chat_models import init_chat_model
from langchain.messages import AIMessage, SystemMessage
from langgraph.errors import GraphRecursionError
from openai import APIError

# Also support running the file directly from the editor.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.agents.data.memory_sqlite import chat_names, open_memory, register_chat
from app.agents.deep_agent import assemble
from app.agents.settings import ROOT, api_key, base_url
from app.agents.shell import ChatShell
from app.agents.tools.preferences import change_preference, preference_context, preferences


@dataclass(frozen=True)
class Context:
    model: str


@lru_cache(maxsize=4)
def chat_model(name: str):
    return init_chat_model(
        model=name,
        model_provider="deepseek",
        api_key=api_key(),
        base_url=base_url(),
        timeout=60,
        max_retries=1,
    )


def build_agent(model_name, saver, shell, notes_dir=None):
    @wrap_model_call
    async def configurable_model(request: ModelRequest, handler) -> ModelResponse:
        context = request.runtime.context
        if context:
            request = request.override(model=chat_model(context.model))
        extra = await preference_context(saver)
        if extra:
            prompt = request.system_message
            request = request.override(system_message=SystemMessage(
                content=(prompt.text if prompt else "") + extra
            ))
        return await handler(request)

    return assemble(chat_model(model_name), saver, shell, configurable_model, Context,
                    notes_dir or ROOT / "data" / "notes")


async def stream_text(agent, message: str, thread_id: str, model_name: str):
    async for chunk in agent.astream(
        {"messages": [{"role": "user", "content": message}]},
        config={"configurable": {"thread_id": thread_id}, "recursion_limit": 60},
        context=Context(model=model_name),
        stream_mode="messages",
        version="v2",
    ):
        if chunk["type"] != "messages":
            continue
        token, metadata = chunk["data"]
        if metadata.get("langgraph_node") != "model" or not isinstance(token, AIMessage):
            continue
        if token.text:
            yield token.text


async def reply(agent, message: str, thread_id: str, model_name: str):
    started = False
    async for text in stream_text(agent, message, thread_id, model_name):
        if not started:
            print("AI: ", end="")
            started = True
        print(text, end="", flush=True)
    print("" if started else "模型没有返回文本。")


HELP = """\
/threads              查看会话，* 表示当前会话
/new [名称]           创建并切换到新会话
/switch 名称          恢复已有会话
/history              查看最近 20 条对话
/memory               查看跨会话偏好
/remember 名称 内容   保存或修改偏好
/forget 名称          移除偏好
/model [模型名]       查看或切换模型
/help                 显示命令
exit 或 quit          退出"""


def valid_thread(name: str) -> bool:
    return bool(re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name))


async def show_history(agent, thread_id: str):
    state = await agent.aget_state({"configurable": {"thread_id": thread_id}})
    messages = state.values.get("messages", [])
    dialogue = [m for m in messages if m.type in {"human", "ai"} and m.text]
    if not dialogue:
        print("当前会话暂无对话。")
    for msg in dialogue[-20:]:
        print("你" if msg.type == "human" else "AI", msg.text)


async def chat_loop(saver, thread: str, model: str, data: Path):
    while True:
        await register_chat(saver, thread)
        shell = await ChatShell.open(saver, thread, data / "workspaces" / thread)
        try:
            agent = build_agent(model, saver, shell, data / "notes")
            print(f"会话 {thread} · 模型 {model} · Bash 目录 {shell.cwd}")
            print("输入 /help 查看命令，输入 exit 退出。")
            while True:
                try:
                    message = input("\nUser: ").strip()
                except EOFError:
                    return
                if not message:
                    continue
                if message.lower() in {"exit", "quit", "/exit"}:
                    return
                command, _, arg = message.partition(" ")
                arg = arg.strip()
                if command == "/help":
                    print(HELP)
                elif command == "/threads":
                    for name in await chat_names(saver):
                        print("*" if name == thread else " ", name)
                elif command in {"/new", "/switch"}:
                    if command == "/new" and not arg:
                        arg = f"chat-{uuid4().hex[:8]}"
                    if not valid_thread(arg):
                        print("会话名限 1 至 64 位字母、数字、下划线或短横线。")
                        continue
                    exists = arg in await chat_names(saver)
                    if command == "/new" and exists:
                        print("会话已存在，可用 /switch 切换。")
                    elif command == "/switch" and not exists:
                        print("没有该会话，可用 /new 创建。")
                    elif arg != thread:
                        thread = arg
                        break
                elif command == "/history":
                    await show_history(agent, thread)
                elif command == "/memory":
                    saved = await preferences(saver)
                    print("\n".join(f"{k} = {v}" for k, v in saved.items()) or "暂无长期偏好。")
                elif command == "/remember":
                    name, _, value = arg.partition(" ")
                    print(await change_preference(saver, name, value))
                elif command == "/forget":
                    print(await change_preference(saver, arg, None))
                elif command == "/model":
                    if arg and arg != model:
                        agent = build_agent(arg, saver, shell, data / "notes")
                        model = arg
                    print(f"当前模型 {model}")
                elif message.startswith("/"):
                    print("未知命令，请输入 /help 查看用法。")
                else:
                    try:
                        await reply(agent, message, thread, model)
                    except GraphRecursionError:
                        print("\n本轮步骤已达上限，请缩小任务范围。")
                    except APIError as error:
                        status = getattr(error, "status_code", None)
                        print(f"\n模型调用失败（{status or type(error).__name__}），请检查网络、密钥和模型名。")
        finally:
            shell.close()


async def main():
    parser = argparse.ArgumentParser(description="Sakura Agent 命令行聊天")
    parser.add_argument("--thread", default="chat-001", help="恢复或新建会话")
    parser.add_argument("--model", default=os.getenv("DEEPSEEK_MODEL") or "deepseek-flash")
    args = parser.parse_args()
    if not valid_thread(args.thread):
        parser.error("会话名限 1 至 64 位字母、数字、下划线或短横线")
    if not api_key():
        parser.error("请在 app/.env 中配置 DEEPSEEK_API_KEY")
    async with open_memory() as saver:
        await chat_loop(saver, args.thread, args.model, ROOT / "data")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n已退出。")
