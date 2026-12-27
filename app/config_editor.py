"""Local resource editor. Only the two Markdown entry points are writable."""

import hashlib
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

import yaml
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .web import render

MAX_BYTES = 128 * 1024
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
HEADER = re.compile(r"^---[ \t]*\n(.*?)\n---[ \t]*\n", re.DOTALL)


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["skill", "rules"]
    name: str = Field(default="", max_length=128)
    content: str = Field(max_length=MAX_BYTES)
    revision: str | None = None


def valid_name(name):
    return len(name) <= 64 and NAME.fullmatch(name)


def inspect_draft(draft: Draft):
    text = draft.content.replace("\r\n", "\n")
    errors = []
    body = text
    description = ""
    if len(text.encode()) > MAX_BYTES or "\0" in text:
        errors.append("仅支持 128 KiB 以内、不含空字符的 UTF-8 文本。")
    if draft.kind == "skill":
        if not valid_name(draft.name):
            errors.append("目录名须为 1 至 64 个小写英文字母或数字，单词之间可用单个短横线。")
        header = HEADER.match(text)
        if not header:
            errors.append("文件顶部需要用两行 --- 包围 YAML 信息，下面另起一行填写执行步骤。")
        else:
            body = text[header.end():]
            source = header[1]
            try:
                if any(isinstance(token, yaml.tokens.AliasToken) for token in yaml.scan(source)):
                    raise ValueError("请直接填写字段值，不使用 YAML 别名。")
                node = yaml.compose(source, Loader=yaml.SafeLoader)
                if not isinstance(node, yaml.MappingNode):
                    raise ValueError("YAML 头部应为 name 和 description 等键值对。")
                seen = set()
                for key, _ in node.value:
                    if not isinstance(key, yaml.ScalarNode) or key.value in seen:
                        raise ValueError(f"第 {key.start_mark.line + 2} 行存在重复或无效字段。")
                    seen.add(key.value)
                meta = yaml.safe_load(source)
                if meta.get("name") != draft.name:
                    errors.append("name 必须是与目录名完全相同的字符串。")
                desc = meta.get("description")
                if not isinstance(desc, str) or not 1 <= len(desc.strip()) <= 1024:
                    errors.append("description 应用 1 至 1024 个字符说明用途和触发条件。")
                else:
                    description = desc.strip()
                if len(str(meta.get("compatibility", ""))) > 500:
                    errors.append("compatibility 不能超过 500 个字符。")
            except yaml.YAMLError as exc:
                mark = getattr(exc, "problem_mark", None)
                line = f"第 {mark.line + 2} 行" if mark else ""
                errors.append(f"YAML 格式有误，请检查{line}的缩进、引号和冒号。")
            except (RecursionError, OverflowError):
                errors.append("YAML 嵌套过深或数值过大。")
            except ValueError as exc:
                errors.append(str(exc))
    if not re.sub(r"<!--.*?-->", "", body, flags=re.DOTALL).strip():
        errors.append("请填写具体的执行步骤。" if draft.kind == "skill" else "全局指令不能为空。")
    return {"errors": errors, "description": description, "body": body}


def read_file(path: Path):
    if path.is_symlink():
        raise HTTPException(400, "不支持符号链接。")
    if not path.exists():
        return "", None
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise HTTPException(400, "只支持 128 KiB 以内的普通文件。")
    raw = path.read_bytes()
    try:
        return raw.decode(), hashlib.sha256(raw).hexdigest()
    except UnicodeDecodeError:
        raise HTTPException(400, "文件必须采用 UTF-8 编码。") from None


def atomic_write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        try:
            tmp.write(text.encode())
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def editor_router(root: Path, data: Path) -> APIRouter:
    router = APIRouter(prefix="/api/editor")
    skills = root / "skills"
    backups = data / "config-history"

    def paths(name: str | None):
        if root.is_symlink() or skills.is_symlink() or backups.is_symlink():
            raise HTTPException(400, "配置目录不能是符号链接。")
        if name is None:
            return root / "AGENTS.md", backups / "AGENTS.md"
        if not valid_name(name) or (skills / name).is_symlink():
            raise HTTPException(400, "无效的技能目录。")
        return skills / name / "SKILL.md", backups / f"skill-{name}.md"

    def load(name=None):
        path, previous = paths(name)
        text, revision = read_file(path)
        draft = Draft(kind="rules" if name is None else "skill", name=name or "",
                      content=text, revision=revision)
        report = inspect_draft(draft)
        if revision is None:
            report["errors"] = ["缺少 " + path.name + "，保存后将创建。"]
        return {**draft.model_dump(), "errors": report["errors"],
                "description": report["description"], "backup": previous.is_file()}

    @router.get("")
    async def inventory():
        rules = load()
        items = []
        for folder in sorted(skills.iterdir()) if skills.exists() else []:
            if not folder.is_dir() and not folder.is_symlink():
                continue
            try:
                items.append(load(folder.name))
            except HTTPException as exc:
                items.append({"kind": "skill", "name": folder.name, "errors": [exc.detail],
                              "blocked": True, "content": "", "description": ""})
        return {"rules": rules, "skills": items}

    @router.post("/check")
    async def check(draft: Draft):
        result = inspect_draft(draft)
        if draft.kind == "skill" and valid_name(draft.name) and not draft.revision:
            path, _ = paths(draft.name)
            if path.exists():
                result["errors"].append("该技能已存在，请从列表打开编辑。")
        return {"errors": result["errors"], "html": render(result["body"]),
                "description": result["description"]}

    @router.post("/previous")
    async def previous(draft: Draft):
        _, backup = paths(draft.name if draft.kind == "skill" else None)
        text, rev = read_file(backup)
        if rev is None:
            raise HTTPException(404, "还没有上一版。")
        return {"content": text}

    @router.put("")
    async def save(draft: Draft, request: Request):
        report = inspect_draft(draft)
        if report["errors"]:
            raise HTTPException(422, "\n".join(report["errors"]))
        if request.app.state.sessions.active:
            raise HTTPException(409, "正在生成回复，请等本轮结束后再保存。")
        target, previous = paths(draft.name if draft.kind == "skill" else None)
        try:
            current, revision = read_file(target)
            if revision != draft.revision:
                raise HTTPException(409, "磁盘文件已更改，请先复制草稿，再重新加载。")
            if current != draft.content:
                if revision:
                    atomic_write(previous, current)
                atomic_write(target, draft.content)
            return load(draft.name if draft.kind == "skill" else None)
        except OSError:
            raise HTTPException(500, "无法写入配置，请检查目录权限和剩余空间。") from None

    return router
