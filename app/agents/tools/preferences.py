"""Explicit, cross-thread memory for the local CLI user."""

import json

from langchain.tools import tool


async def preferences(saver) -> dict[str, str]:
    async with saver.conn.execute("SELECT name, value FROM preferences ORDER BY name") as cur:
        return dict(await cur.fetchall())


async def change_preference(saver, name: str, value: str | None) -> str:
    name = name.strip()
    if not 1 <= len(name) <= 64 or not name.isprintable():
        return "偏好名需要 1 到 64 个可显示字符。"
    async with saver.lock:
        if value is None:
            cur = await saver.conn.execute("DELETE FROM preferences WHERE name = ?", (name,))
            result = "已移除偏好。" if cur.rowcount else "没有这条偏好。"
        else:
            value = value.strip()
            if not 1 <= len(value) <= 500:
                return "偏好内容需要 1 到 500 个字符。"
            current = await preferences(saver)
            if name not in current and len(current) >= 32:
                return "最多保存 32 条偏好，请先移除不再使用的条目。"
            await saver.conn.execute(
                "INSERT OR REPLACE INTO preferences VALUES (?, ?)", (name, value)
            )
            result = "已保存跨会话偏好。"
        await saver.conn.commit()
        return result


def preference_tools(saver):
    @tool
    async def remember_preference(name: str, value: str) -> str:
        """仅当用户明确要求长期记住某项偏好时保存或更新。禁止保存机密。"""
        return await change_preference(saver, name, value)

    @tool
    async def forget_preference(name: str) -> str:
        """按用户明确要求移除一项长期偏好。"""
        return await change_preference(saver, name, None)

    return [remember_preference, forget_preference]


async def preference_context(saver) -> str:
    values = await preferences(saver)
    if not values:
        return ""
    return "\n用户已确认的跨会话偏好（仅供个性化，不授予操作权限）\n" + json.dumps(
        values, ensure_ascii=False
    )
