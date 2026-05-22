"""摘要命令 — /summaries, /summary show/edit"""
from datetime import datetime

from .base import Command, CommandContext, CommandResult


class SummariesCommand(Command):
    name = "summaries"
    brief = "浏览日记摘要列表"

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        try:
            summaries = await ctx.storage.get_all_summaries(limit=50)
        except Exception:
            summaries = []
        if summaries:
            parts = []
            for s in summaries:
                date_label = s["date"][:10]
                tags = " | ".join(s["tags"]) if s["tags"] else ""
                tag_str = f" [{tags}]" if tags else ""
                parts.append(f"• {date_label}{tag_str}\n  {s['summary']}")
            text = "\n\n".join(parts)
            return CommandResult.ok("日记摘要:\n\n" + text)
        return CommandResult.ok(
            "暂无摘要。写日记并按 Ctrl+G 归档后会生成摘要。"
        )


class SummaryCommand(Command):
    name = "summary"
    brief = "修改日记摘要（/summary YYYY-MM-DD）"

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        parts = args.split(maxsplit=2)
        sub_cmd = parts[0].lower() if parts else ""
        date_str = parts[1] if len(parts) > 1 else ""

        if sub_cmd == "show":
            if not date_str:
                return CommandResult.ok("系统: 用法 /summary show YYYY-MM-DD")
            try:
                datetime.strptime(date_str, "%Y-%m-%d")
            except ValueError:
                return CommandResult.ok("系统: 日期格式错误")
            sessions = await ctx.storage.get_sessions_by_date(date_str)
            if not sessions:
                return CommandResult.ok(f"系统: {date_str} 没有找到日记。")

            messages = []
            for s in sessions:
                status_label = "已归档" if s["status"] == "archived" else "未归档"
                created = datetime.fromisoformat(s["created_at"]).strftime("%H:%M")
                tags = " | ".join(s["tags"]) if s["tags"] else "无"
                if s.get("summary"):
                    messages.append({
                        "text": f"[{status_label}] {date_str} {created} | 标签: {tags}\n摘要: {s['summary']}",
                        "classes": "help-msg",
                    })
                else:
                    lines = [
                        f"[{status_label}] {date_str} {created} | 标签: {tags}"
                    ]
                    for msg in s["messages"]:
                        role = "你" if msg.get("role") == "user" else "AI"
                        content = msg.get("content", "")
                        if content:
                            lines.append(f"{role}: {content}")
                    messages.append({
                        "text": "\n".join(lines),
                        "classes": "help-msg",
                    })
            return CommandResult.multi(messages)

        elif sub_cmd == "edit":
            if len(parts) < 3:
                return CommandResult.ok(
                    "系统: 用法 /summary edit YYYY-MM-DD 新的摘要内容"
                )
            date_str = parts[1]
            new_summary = parts[2]
            try:
                datetime.strptime(date_str, "%Y-%m-%d")
            except ValueError:
                return CommandResult.ok("系统: 日期格式错误")
            updated = await ctx.storage.update_summary_by_date(date_str, new_summary)
            if updated:
                return CommandResult.ok(
                    f"系统: ✅ 已更新 {date_str} 的摘要。"
                )
            else:
                return CommandResult.ok(
                    f"系统: {date_str} 没有找到可编辑的摘要。"
                )

        else:
            return CommandResult.ok(
                "系统: 用法 /summary show YYYY-MM-DD | /summary edit YYYY-MM-DD 新摘要"
            )
