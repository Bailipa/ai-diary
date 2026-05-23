"""Web search service — Tavily API via httpx."""
import logging
import httpx

logger = logging.getLogger("ai_diary.search")


class WebSearchService:
    """Search the web via Tavily API."""

    def __init__(self, api_key: str = ""):
        self.api_key = api_key

    async def search(self, query: str, max_results: int = 5) -> dict:
        if not self.api_key:
            return {"ok": False, "error": "未配置 Tavily API Key。请在 config.json search.tavily_api_key 中设置。"}
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key": self.api_key,
                        "query": query,
                        "max_results": max_results,
                        "search_depth": "basic",
                        "include_answer": True,
                        "include_raw_content": False,
                    },
                    timeout=httpx.Timeout(30.0, connect=10.0),
                )
                if resp.status_code >= 400:
                    detail = resp.text[:200]
                    if resp.status_code == 401:
                        detail = "API Key 无效"
                    elif resp.status_code == 429:
                        detail = "API 限流，稍后重试"
                    return {"ok": False, "error": f"搜索失败 ({resp.status_code}): {detail}"}
                data = resp.json()
                results = data.get("results", [])
                return {
                    "ok": True,
                    "answer": data.get("answer", ""),
                    "results": [
                        {"title": r.get("title", ""), "url": r.get("url", ""), "content": r.get("content", "")}
                        for r in results[:max_results]
                    ],
                }
        except httpx.TimeoutException:
            return {"ok": False, "error": "搜索超时，请稍后重试"}
        except Exception as e:
            logger.warning("Tavily search error: %s", e)
            return {"ok": False, "error": str(e)}
