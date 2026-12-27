"""Local chat runtime. Each live thread owns its Bash process and approval queue."""

import asyncio
import json
import logging
import secrets
from collections import OrderedDict
from contextlib import suppress
from pathlib import Path

import anyio
from langgraph.errors import GraphRecursionError
from markdown_it import MarkdownIt
from openai import APIError

from .agents import langchain_ as chat

log = logging.getLogger(__name__)
markdown = MarkdownIt("commonmark", {"html": False, "breaks": True}).enable("table").disable("image")


def render(text):
    return markdown.render(text)


def event(kind, payload):
    return f"event: {kind}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


class Turn:
    def __init__(self):
        self.events = asyncio.Queue()
        self.pending = {}
        self.task = None

    async def ask(self, tool, args):
        key = secrets.token_urlsafe(24)
        decision = asyncio.get_running_loop().create_future()
        self.pending[key] = decision
        self.events.put_nowait(event("approval", {"id": key, "tool": tool, "args": args}))
        try:
            return await asyncio.wait_for(decision, 120)
        except TimeoutError:
            return False
        finally:
            self.pending.pop(key, None)
            self.events.put_nowait(event("resolved", {"id": key}))

    def resolve(self, key, allow):
        decision = self.pending.get(key)
        if decision is None or decision.done():
            return False
        decision.set_result(allow)
        return True

    async def produce(self, agent, thread, model, message):
        parts = []
        try:
            async for text in chat.stream_text(agent, message, thread, model):
                parts.append(text)
                self.events.put_nowait(event("delta", {"text": text}))
            if parts:
                self.events.put_nowait(event("done", {"html": render("".join(parts))}))
            else:
                self.events.put_nowait(event("error", {"message": "模型没有返回文本，请重试。"}))
        except APIError as exc:
            code = getattr(exc, "status_code", None)
            reason = {401: "请检查 DeepSeek 密钥", 402: "模型余额不足", 429: "请求过于频繁"}.get(
                code, "请检查网络连接和模型配置"
            )
            self.events.put_nowait(event("error", {"message": f"模型调用失败，{reason}。"}))
        except GraphRecursionError:
            self.events.put_nowait(event("error", {"message": "已达到本轮步骤上限，请缩小任务范围。"}))
        except Exception as exc:
            log.error("Agent failed (%s)", type(exc).__name__)
            self.events.put_nowait(event("error", {"message": "本次回复中断，请重试。"}))
        finally:
            self.events.put_nowait(None)


class Sessions:
    def __init__(self, saver, data: Path, model: str):
        self.saver = saver
        self.data = data
        self.model = model
        self.live = OrderedDict()
        self.active = {}
        self.lock = asyncio.Lock()

    async def get(self, thread):
        async with self.lock:
            if thread in self.live:
                self.live.move_to_end(thread)
                return self.live[thread][1]
            if len(self.live) >= 5:
                oldest = next(name for name in self.live if name not in self.active)
                self.live.pop(oldest)[0].close()
            shell = await chat.ChatShell.open(self.saver, thread, self.data / "workspaces" / thread)

            async def ask(tool, args):
                turn = self.active.get(thread)
                return await turn.ask(tool, args) if turn else False

            shell.ask = ask
            agent = chat.build_agent(self.model, self.saver, shell, self.data / "notes")
            self.live[thread] = (shell, agent)
            return agent

    async def stream(self, thread, message, turn):
        try:
            agent = await self.get(thread)
            turn.task = asyncio.create_task(turn.produce(agent, thread, self.model, message))
            yield event("start", {"thread": thread})
            while True:
                try:
                    chunk = await asyncio.wait_for(turn.events.get(), 10)
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                if chunk is None:
                    break
                yield chunk
        except Exception as exc:
            log.error("Stream failed (%s)", type(exc).__name__)
            yield event("error", {"message": "无法启动会话，请检查本地配置。"})
        finally:
            # Starlette cancels the response scope on disconnect. Clean up pending
            # approvals before accepting another message in this thread.
            with anyio.CancelScope(shield=True):
                if turn.task and not turn.task.done():
                    turn.task.cancel()
                    with suppress(asyncio.CancelledError):
                        await turn.task
                self.active.pop(thread, None)

    def close(self):
        for turn in self.active.values():
            if turn.task:
                turn.task.cancel()
        for shell, _ in self.live.values():
            shell.close()
