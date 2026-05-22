"""会话相关命令 — /history, /archive"""
from datetime import datetime

from .base import Command, CommandContext, CommandResult


class HistoryCommand(Command):
    name = "history"
    brief = "查看历史日记（/history 或 /history YYYY-MM-DD）"
    tool_schema = {
        "type": "function",
        "function": {
            "name": "view_history",
            "description": "查看历史日记。用户询问'之前写了什么'或提到过去日期时调用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {
                        "type": "string",
                        "description": "日期 YYYY-MM-DD。留空则列出所有有日记的日期",
                    }
                },
                "required": [],
            },
        },
    }

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        args = args.strip()
        if not args:
            dates = await ctx.storage.get_distinct_diary_dates(limit=20)
            if not dates:
                return CommandResult.ok(
                    "系统: 还没有写过日记。开始对话并按 Ctrl+G 归档吧。"
                )
            date_list = "\n".join([f"  • {d}" for d in dates])
            return CommandResult.ok(
                f"日记日期列表（最近 20 天）：\n{date_list}\n\n"
                "输入 /history YYYY-MM-DD 查看指定日期的日记。"
            )
        else:
            date_str = args
            try:
                datetime.strptime(date_str, "%Y-%m-%d")
            except ValueError:
                return CommandResult.fail(
                    "日期格式错误", "系统: 日期格式错误，请使用 YYYY-MM-DD。例如 /history 2026-05-01"
                )
            sessions = await ctx.storage.get_archived_sessions(date_str=date_str)
            if not sessions:
                return CommandResult.ok(f"系统: 没有找到 {date_str} 的日记。")

            messages = []
            for s in sessions:
                created = datetime.fromisoformat(s["created_at"]).strftime(
                    "%Y-%m-%d %H:%M"
                )
                tags = " | ".join(s["tags"]) if s["tags"] else "无"
                lines = [f"--- {created} | 标签: {tags} ---"]
                for msg in s["messages"]:
                    role = "你" if msg.get("role") == "user" else "AI"
                    content = msg.get("content", "")
                    if content:
                        lines.append(f"{role}: {content}")
                if s.get("summary"):
                    lines.append(f"\n[总结] {s['summary']}")
                messages.append({"text": "\n".join(lines), "classes": "ai-msg"})
            return CommandResult.multi(messages)

    async def execute_tool(self, arguments: dict, ctx: CommandContext) -> dict:
        date_str = arguments.get("date", "").strip()
        if not date_str:
            dates = await ctx.storage.get_distinct_diary_dates(limit=20)
            return {"ok": True, "dates": dates}
        try:
            datetime.strptime(date_str, "%Y-%m-%d")
        except ValueError:
            return {"ok": False, "error": f"日期格式错误: {date_str}, 需要 YYYY-MM-DD"}
        sessions = await ctx.storage.get_archived_sessions(date_str=date_str)
        if not sessions:
            return {"ok": True, "sessions": [], "message": f"没有找到 {date_str} 的日记"}
        result_sessions = []
        for s in sessions:
            msgs = []
            for msg in s["messages"]:
                content = msg.get("content", "")
                if content:
                    msgs.append({"role": msg.get("role"), "content": content[:500]})
            result_sessions.append({
                "created_at": s["created_at"],
                "messages": msgs,
                "summary": s.get("summary"),
                "tags": s["tags"],
            })
        return {"ok": True, "date": date_str, "sessions": result_sessions}


class ArchiveCommand(Command):
    name = "archive"
    brief = "归档当前会话"

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        session_id = ctx.session_manager.current_session_id
        if not session_id:
            return CommandResult.fail("没有活跃会话", "系统: 没有可归档的会话。")
        return CommandResult.ok(effects=["archive"])
