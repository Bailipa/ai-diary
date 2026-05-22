"""倒数日命令 — /countdown, /countdowns"""
import re
from datetime import datetime

from .base import Command, CommandContext, CommandResult


class CountdownAddCommand(Command):
    name = "countdown"
    brief = "添加倒数日（/countdown add <标题> <YYYY-MM-DD>）"
    requires_confirmation = True
    tool_schema = {
        "type": "function",
        "function": {
            "name": "add_countdown",
            "description": "添加一个倒数日提醒。用户提到日期事件时调用此工具，不追问确认。日期必须从上下文'当前日期'计算为绝对格式YYYY-MM-DD。",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "事件标题，使用用户原话中的关键词，不超过15个字"},
                    "target_date": {"type": "string", "description": "目标日期 YYYY-MM-DD，必须从当前日期推算为绝对日期"},
                },
                "required": ["title", "target_date"],
            },
        },
    }

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        if not args.startswith("add"):
            return CommandResult.ok(
                "系统: 用法 /countdown add <标题> <YYYY-MM-DD>"
            )

        sub_args = args[3:].strip()
        parts = sub_args.rsplit(" ", 1)
        if len(parts) < 2:
            return CommandResult.ok(
                "系统: 请提供标题和日期，格式: /countdown add 春节 2026-02-17"
            )

        title, date_str = parts[0], parts[1]
        try:
            datetime.strptime(date_str, "%Y-%m-%d")
        except ValueError:
            return CommandResult.ok(
                "系统: 日期格式错误，请使用 YYYY-MM-DD 格式"
            )

        try:
            await ctx.countdown_manager.add_countdown(title, date_str)
            days = (
                datetime.strptime(date_str, "%Y-%m-%d").date()
                - datetime.now().date()
            ).days
        except Exception as e:
            return CommandResult.fail(str(e), f"系统: 添加失败 - {e}")

        return CommandResult.ok(
            f"系统: ✅ 已添加倒数日 '{title}'（还有 {days} 天）",
            effects=["update_sidebar"],
        )

    async def execute_tool(self, arguments: dict, ctx: CommandContext) -> dict:
        title = arguments.get("title", "").strip().rstrip("，,。.")
        target_date = arguments.get("target_date", "").strip()
        if not title:
            return {"ok": False, "error": "缺少事件标题"}
        if not target_date:
            return {"ok": False, "error": "缺少目标日期"}
        try:
            datetime.strptime(target_date, "%Y-%m-%d")
        except ValueError:
            return {"ok": False, "error": "日期格式错误，需要 YYYY-MM-DD"}
        try:
            await ctx.countdown_manager.add_countdown(title, target_date)
            return {"ok": True, "title": title, "target_date": target_date}
        except Exception as e:
            return {"ok": False, "error": str(e)}


class CountdownsListCommand(Command):
    name = "countdowns"
    brief = "查看所有倒数日"

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        try:
            cds = await ctx.countdown_manager.list_upcoming()
        except Exception:
            cds = []
        if cds:
            text = "\n".join(
                [f"• {c['title']} - 还有 {c['days_left']} 天" for c in cds]
            )
            return CommandResult.ok("倒数日:\n" + text)
        return CommandResult.ok("暂无倒数日。使用 /countdown add 添加倒数日。")
