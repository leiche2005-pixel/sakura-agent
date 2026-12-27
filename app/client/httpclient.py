import httpx

from ..agents.settings import api_key


async def request_tool(name: str, **payload) -> dict:
    if not api_key():
        return {"error": "缺少 DEEPSEEK_API_KEY"}
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"https://api.deepseek.com/v1/tools/{name}",
                json=payload,
                headers={"Authorization": f"Bearer {api_key()}"},
            )
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as exc:
        return {"error": "网页服务请求失败", "status_code": exc.response.status_code}
    except httpx.RequestError:
        return {"error": "网页服务连接失败或超时"}
    except ValueError:
        return {"error": "网页服务响应解析失败"}


async def search(query: str) -> dict:
    return await request_tool("search", query=query)
