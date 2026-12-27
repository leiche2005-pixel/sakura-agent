from ipaddress import ip_address
from urllib.parse import urlsplit

from langchain.tools import tool

from ...client.httpclient import request_tool, search


@tool
async def web_search(query: str) -> dict:
    """联网检索公开资料，支持 site:、lang:、after: 和 before:。"""
    return await search(query)


@tool
async def fetch_url(url: str, offset: int = 0) -> dict:
    """通过 DeepSeek 读取公开网页的 Markdown。用返回的 next_offset 继续读取。"""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").rstrip(".")
        if (parts.scheme not in {"http", "https"} or parts.username is not None
                or not host or len(url) > 8192 or host.endswith((".local", ".localhost"))
                or offset < 0):
            raise ValueError
        try:
            address = ip_address(host)
        except ValueError:
            if "." not in host:
                raise ValueError from None
        else:
            if not address.is_global:
                raise ValueError
    except ValueError:
        return {"error": "请提供不含认证信息的公开 HTTP(S) 网页链接及非负偏移量。"}
    result = await request_tool("fetch", url=url)
    if "error" in result:
        return result
    body = result.get("content", "")
    end = offset + 12000
    return {"url": url, "title": result.get("title", ""), "content": body[offset:end],
            "next_offset": end if len(body) > end else None}
