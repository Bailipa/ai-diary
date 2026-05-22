"""全文搜索命令 — /search"""
import re
from .base import Command, CommandContext, CommandResult


class SearchCommand(Command):
    name = "search"
    brief = "全文搜索日记（/search <关键词> [-t 标签] [--from 日期] [--to 日期]）"

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        if not args.strip():
            return CommandResult.ok(
                "系统: 用法 /search <关键词> [-t 标签] [--from YYYY-MM-DD] [--to YYYY-MM-DD]"
            )

        tag = None
        date_from = None
        date_to = None

        tag_match = re.search(r"-t\s+(\S+)", args)
        if tag_match:
            tag = tag_match.group(1)

        from_match = re.search(r"--from\s+(\S+)", args)
        if from_match:
            date_from = from_match.group(1)

        to_match = re.search(r"--to\s+(\S+)", args)
        if to_match:
            date_to = to_match.group(1)

        query = args
        for pattern in [r"-t\s+\S+", r"--from\s+\S+", r"--to\s+\S+"]:
            query = re.sub(pattern, "", query)
        query = query.strip()

        if not query:
            return CommandResult.ok(
                "系统: 请输入搜索关键词。用法 /search <关键词> [-t 标签]"
            )

        try:
            results = await ctx.storage.search_messages(
                query, tag=tag, date_from=date_from, date_to=date_to, limit=20
            )
        except Exception as e:
            return CommandResult.fail(str(e), f"系统: 搜索失败 - {e}")

        if not results:
            filters = []
            if tag:
                filters.append(f"标签={tag}")
            if date_from:
                filters.append(f">={date_from}")
            if date_to:
                filters.append(f"<={date_to}")
            filter_str = f"（{', '.join(filters)}）" if filters else ""
            return CommandResult.ok(
                f"系统: 未找到与「{query}」{filter_str}相关的结果。"
            )

        lines = [f"搜索「{query}」共 {len(results)} 条结果：", ""]
        for i, r in enumerate(results, 1):
            role_label = "你" if r["role"] == "user" else "AI"
            content_preview = r["content"][:120]
            lines.append(
                f"{i}. [{r['date']}] {role_label}: {content_preview}"
            )

        return CommandResult.ok("\n".join(lines))
