"""Sakura single-user web application. Run one Uvicorn worker on loopback."""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .agents import langchain_ as chat
from .agents.settings import ROOT, api_key
from .agents.tools.markdown_tools import note_tools
from .web import Sessions, Turn, render
from .config_editor import editor_router

STATIC = Path(__file__).parent / "static"


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Message(Input):
    message: str = Field(min_length=1, max_length=32000)


class Rename(Input):
    title: str = Field(min_length=1, max_length=80)


class Archive(Input):
    archived: bool


class Decision(Input):
    allow: bool


def create_app(data: Path = ROOT / "data", resources: Path = ROOT / "app" / "resources") -> FastAPI:
    model = os.getenv("DEEPSEEK_MODEL") or "deepseek-flash"

    @asynccontextmanager
    async def lifespan(app):
        async with chat.open_memory(data / "agent_memory.db") as saver:
            app.state.sessions = Sessions(saver, data, model)
            try:
                yield
            finally:
                app.state.sessions.close()

    app = FastAPI(title="Sakura Agent", lifespan=lifespan)
    app.include_router(editor_router(resources, data))
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.url.path.startswith("/api/"):
            if (origin and origin != f"{request.url.scheme}://{request.headers['host']}") or (
                request.method != "GET" and request.headers.get("x-sakura") != "web"
            ):
                return JSONResponse({"detail": "仅允许本机同源请求。"}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
            "style-src 'self' 'unsafe-inline'; form-action 'self'"
        )
        if request.url.path in {"/docs", "/docs/oauth2-redirect", "/redoc"}:
            # FastAPI's documentation pages load Swagger UI / ReDoc from jsDelivr.
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; frame-ancestors 'none'; object-src 'none'; "
                "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
                "font-src 'self' https://fonts.gstatic.com; img-src 'self' data: https://fastapi.tiangolo.com"
            )
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.get("/")
    async def index():
        return FileResponse(STATIC / "index.html")

    async def known(thread: str):
        sessions = app.state.sessions
        if not chat.valid_thread(thread) or thread not in await chat.chat_names(sessions.saver):
            raise HTTPException(404, "找不到会话。")
        return sessions

    async def update(sql, *args):
        db = app.state.sessions.saver
        async with db.lock:
            await db.conn.execute(sql, args)
            await db.conn.commit()

    @app.get("/api/chats")
    async def chats():
        saver = app.state.sessions.saver
        async with saver.conn.execute("""
            SELECT c.name, COALESCE(m.title, c.name), COALESCE(m.archived, 0)
            FROM chats c LEFT JOIN chat_meta m ON c.name = m.name
            ORDER BY COALESCE(m.updated, 0) DESC, c.rowid DESC
        """) as cur:
            items = [{"id": name, "title": title, "archived": bool(archived)}
                     async for name, title, archived in cur if chat.valid_thread(name)]
        return {"chats": items, "model": model, "configured": bool(api_key())}

    @app.post("/api/chats", status_code=201)
    async def create_chat():
        thread = f"chat-{uuid4().hex}"
        await chat.register_chat(app.state.sessions.saver, thread)
        await update("INSERT INTO chat_meta(name,title,updated) VALUES (?, ?, unixepoch())",
                     thread, "新对话")
        return {"id": thread, "title": "新对话", "archived": False}

    @app.patch("/api/chats/{thread}")
    async def edit_chat(thread: str, changes: Rename | Archive):
        sessions = await known(thread)
        if thread in sessions.active:
            raise HTTPException(409, "请等本轮结束再修改会话。")
        if isinstance(changes, Rename):
            await update("""INSERT INTO chat_meta(name,title) VALUES (?,?)
                          ON CONFLICT(name) DO UPDATE SET title=excluded.title""",
                         thread, changes.title)
        else:
            await update("""INSERT INTO chat_meta(name,archived) VALUES (?,?)
                          ON CONFLICT(name) DO UPDATE SET archived=excluded.archived""",
                         thread, changes.archived)
        return {"ok": True}

    @app.get("/api/chats/{thread}/messages")
    async def history(thread: str):
        sessions = await known(thread)
        if not api_key():
            raise HTTPException(503, "请在 app/.env 中配置 DEEPSEEK_API_KEY 并重启服务。")
        agent = await sessions.get(thread)
        state = await agent.aget_state({"configurable": {"thread_id": thread}})
        return [{"role": m.type, "text": m.text, "html": render(m.text) if m.type == "ai" else ""}
                for m in state.values.get("messages", []) if m.type in {"human", "ai"} and m.text]

    @app.post("/api/chats/{thread}/stream")
    async def send(thread: str, body: Message):
        sessions = await known(thread)
        if not api_key():
            raise HTTPException(503, "请在 app/.env 中配置 DEEPSEEK_API_KEY 并重启服务。")
        if thread in sessions.active or len(sessions.active) >= 4:
            raise HTTPException(409, "会话正在生成回复，请稍后重试。")
        turn = sessions.active[thread] = Turn()
        try:
            await update("""INSERT INTO chat_meta(name, title, updated) VALUES (?, ?, unixepoch())
                          ON CONFLICT(name) DO UPDATE SET updated=excluded.updated,
                          title=CASE WHEN title IS NULL OR title='新对话' THEN excluded.title ELSE title END""",
                         thread, " ".join(body.message.split())[:40])
        except BaseException:
            sessions.active.pop(thread, None)
            raise
        return StreamingResponse(sessions.stream(thread, body.message, turn),
                                 media_type="text/event-stream",
                                 headers={"X-Accel-Buffering": "no"})

    @app.post("/api/chats/{thread}/approvals/{key}")
    async def decide(thread: str, key: str, body: Decision):
        turn = app.state.sessions.active.get(thread)
        if not turn or not turn.resolve(key, body.allow):
            raise HTTPException(409, "该操作已处理或超时。")
        return {"ok": True}

    @app.get("/api/memory")
    async def memory():
        return await chat.preferences(app.state.sessions.saver)

    @app.get("/api/notes")
    async def notes():
        listing, *_ = note_tools(data / "notes")
        return await listing.ainvoke({})

    @app.get("/api/notes/{title}")
    async def note(title: str, offset: int = 0):
        _, read, *_ = note_tools(data / "notes")
        content = await read.ainvoke({"title": title, "offset": offset})
        body, marker, _ = content.rpartition(f"\n[下一页 offset={max(offset, 0) + 12000}]")
        return {"html": render(body if marker else content), "more": bool(marker)}

    return app


app = create_app()
