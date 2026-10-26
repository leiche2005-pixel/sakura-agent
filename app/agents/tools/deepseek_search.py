from ...client import httpclient as s
from langchain.tools import tool

@tool
async def web_search(query:str) ->dict:
    '''搜索互联网信息
        Args:
            query:需要搜索的关键词
        site:	DeepSeek site:github.com	将结果限制在指定站点，指定多个时用空格分隔并通过 OR 连接，例如 DeepSeek site:github.com OR site:huggingface.co。
        -site:	DeepSeek -site:example.com	排除指定站点，指定多个时用空格分隔。
        -	DeepSeek -广告	排除包含指定关键词的网页，指定多个时用空格分隔。
        -"..."	DeepSeek -"release notes"	排除包含指定短语的网页，短语内可以包含空格，指定多个时用空格分隔。
        "..."	DeepSeek "精确短语"	精确匹配指定短语，指定多个时用空格分隔。
        lang:	DeepSeek lang:zh,en	将结果限制在指定语言，多种语言用逗号分隔，例如 lang:zh,en。
        after:	DeepSeek after:2025 或 DeepSeek after:2025-01-01	将结果限制在指定日期之后发布的网页。
        before:	DeepSeek before:2026 或 DeepSeek before:2026-06-01	将结果限制在指定日期之前发布的网页。
    '''
    if not s.api_key or not s.base_url:
        return {"error": "搜索 API 配置缺失"}
    try:
        return await s.search(query)
    except s.httpx.HTTPStatusError as exc:
        return {
            "error" : "搜索服务返回错误",
            "status_code":exc.response.status_code
        }
    except s.httpx.RequestError:
        return{
            "error":"搜索服务连接失败或超时"
        }
