"""Shared Markdown notes, separate from per-thread workspaces."""

from pathlib import Path
from typing import Literal

from langchain.tools import tool


def note_tools(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)

    def note_path(title: str) -> Path:
        name = title.strip().removesuffix(".md")
        if (not name or len(name.encode()) > 180 or name.startswith(".")
                or not name.isprintable() or "/" in name or "\\" in name):
            raise ValueError("请使用单个笔记标题，不能含目录或隐藏文件名。")
        path = directory / (name + ".md")
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError("仅支持普通 Markdown 文件。")
        return path

    @tool
    def list_notes(keyword: str = "") -> list[str]:
        """列出跨会话 Markdown 笔记，可按标题或正文关键词筛选。"""
        found = []
        for path in sorted(directory.glob("*.md")):
            if path.is_symlink() or not path.is_file():
                continue
            try:
                if (keyword.casefold() in path.stem.casefold()
                        or keyword.casefold() in path.read_text(encoding="utf-8").casefold()):
                    found.append(path.name)
            except (OSError, UnicodeError):
                continue
        return found

    @tool
    def read_note(title: str, offset: int = 0) -> str:
        """从字符偏移 offset 开始读取一篇笔记，每次最多 12000 个字符。"""
        try:
            with note_path(title).open(encoding="utf-8") as stream:
                start = max(offset, 0)
                remaining = start
                while remaining:
                    chunk = stream.read(min(remaining, 12000))
                    if not chunk:
                        return ""
                    remaining -= len(chunk)
                content = stream.read(12001)
            return content[:12000] + (f"\n[下一页 offset={start+12000}]" if len(content) > 12000 else "")
        except (ValueError, OSError, OverflowError) as exc:
            return f"读取失败 {exc}"

    @tool
    def save_note(title: str, content: str, mode: Literal["create", "append", "replace"] = "create") -> str:
        """保存 Markdown 笔记。默认新建，append 追加，replace 替换全文。"""
        try:
            path = note_path(title)
            if mode == "replace" and not path.exists():
                return "笔记不存在，请先新建。"
            with path.open({"create": "x", "append": "a", "replace": "w"}[mode], encoding="utf-8") as f:
                f.write(content.rstrip() + "\n")
            return f"已保存 {path.name}"
        except FileExistsError:
            return "笔记已存在，请先读取再决定是否追加或替换。"
        except (ValueError, OSError) as exc:
            return f"保存失败 {exc}"

    @tool
    def delete_note(title: str) -> str:
        """按用户明确要求删除指定的共享 Markdown 笔记。"""
        try:
            note_path(title).unlink()
            return "已删除笔记。"
        except (ValueError, OSError) as exc:
            return f"删除失败 {exc}"

    return [list_notes, read_note, save_note, delete_note]
