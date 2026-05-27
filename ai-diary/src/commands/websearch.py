"""网页搜索命令 — /searchweb + web_search tool"""
from .base import Command, CommandContext, CommandResult


class WebSearchCommand(Command):
    name = "searchweb"
    brief = "搜索网页（/searchweb <关键词>）"
    _extra_tool_schemas = [
        {
            "type": "function",
            "function": {
                "name": "web_search",
                "description": "搜索互联网获取最新信息。用户问新闻、时事、查询信息时调用。支持中英文搜索。搜索结果由系统注入上下文，你无需手动处理。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "搜索关键词或问题"},
                        "max_results": {
                            "type": "integer",
                            "description": "返回结果数，默认 5",
                            "default": 5,
                        },
                    },
                    "required": ["query"],
                },
            },
        },
    ]

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        query = args.strip()
        if not query:
            return CommandResult.ok("系统: 用法 /searchweb <关键词>")
        if not ctx.web_search_service:
            return CommandResult.ok("系统: 未配置搜索服务")
        result = await ctx.web_search_service.search(query)
        if not result.get("ok"):
            return CommandResult.ok(f"系统: {result.get('error', '搜索失败')}")
        lines = []
        if result.get("answer"):
            lines.append(result["answer"])
            lines.append("")
        for i, r in enumerate(result.get("results", []), 1):
            lines.append(f"[{i}] {r['title']}")
            lines.append(f"    {r['url']}")
            lines.append(f"    {r['content'][:120]}")
        return CommandResult.ok("\n".join(lines))

    async def execute_tool(self, arguments: dict, ctx: CommandContext) -> dict:
        query = arguments.get("query", "").strip()
        try:
            max_results = int(arguments.get("max_results", 5))
        except (ValueError, TypeError):
            max_results = 5
        if not query:
            return {"ok": False, "error": "缺少搜索关键词"}
        if not ctx.web_search_service:
            return {"ok": False, "error": "未配置搜索服务"}
        result = await ctx.web_search_service.search(query, max_results)
        if not result.get("ok"):
            return {"ok": False, "error": result.get("error", "搜索失败")}
        return {
            "ok": True,
            "query": query,
            "count": len(result.get("results", [])),
            "answer": result.get("answer", ""),
            "results": result.get("results", []),
        }
