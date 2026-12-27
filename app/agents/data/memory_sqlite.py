from contextlib import asynccontextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from ..settings import ROOT


@asynccontextmanager
async def open_memory(path: Path = ROOT / "data" / "agent_memory.db"):
    path.parent.mkdir(parents=True, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(str(path)) as saver:
        await saver.setup()
        await saver.conn.execute(
            "CREATE TABLE IF NOT EXISTS shell_directories "
            "(thread_id TEXT PRIMARY KEY, cwd TEXT NOT NULL)"
        )
        await saver.conn.executescript("""
            CREATE TABLE IF NOT EXISTS chats (name TEXT PRIMARY KEY);
            INSERT OR IGNORE INTO chats SELECT DISTINCT thread_id FROM checkpoints;
            CREATE TABLE IF NOT EXISTS preferences (name TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS chat_meta (
                name TEXT PRIMARY KEY, title TEXT, updated INTEGER, archived INTEGER DEFAULT 0
            );
        """)
        await saver.conn.commit()
        yield saver


async def register_chat(saver: AsyncSqliteSaver, name: str):
    async with saver.lock:
        await saver.conn.execute("INSERT OR IGNORE INTO chats VALUES (?)", (name,))
        await saver.conn.commit()


async def chat_names(saver: AsyncSqliteSaver) -> list[str]:
    async with saver.conn.execute("SELECT name FROM chats ORDER BY rowid DESC") as cursor:
        return [name async for (name,) in cursor]


async def load_directory(saver: AsyncSqliteSaver, thread_id: str, workspace: Path) -> Path:
    async with saver.conn.execute(
        "SELECT cwd FROM shell_directories WHERE thread_id = ?", (thread_id,)
    ) as cursor:
        row = await cursor.fetchone()
    if row:
        directory = (workspace / row[0]).resolve()
        if directory.is_relative_to(workspace) and directory.is_dir():
            return directory
    return workspace


async def save_directory(saver: AsyncSqliteSaver, thread_id: str, relative: Path):
    async with saver.lock:
        await saver.conn.execute(
            "INSERT OR REPLACE INTO shell_directories (thread_id, cwd) VALUES (?, ?)",
            (thread_id, str(relative)),
        )
        await saver.conn.commit()
