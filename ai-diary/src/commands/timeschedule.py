"""时间表命令 — /time add|delete|list + timeslot tools"""
import re
from datetime import datetime

from .base import Command, CommandContext, CommandResult


class TimeScheduleCommand(Command):
    name = "time"
    brief = "管理时间表（/time add|delete|list）"
    requires_confirmation = False
    tool_schema = None
    _extra_tool_schemas = [
        {
            "type": "function",
            "function": {
                "name": "upsert_timeslot",
                "description": "记录活动时间段。用户提到活动时调用。start_time=上一活动end_time或当前时间，end_time=当前时间。同start_time自动覆盖更新。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "start_time": {"type": "string", "description": "开始时间 HH:MM"},
                        "end_time": {"type": "string", "description": "结束时间 HH:MM"},
                        "activity": {"type": "string", "description": "活动名称，简短描述，不超过15字"},
                    },
                    "required": ["start_time", "end_time", "activity"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "clear_timeslot",
                "description": "清除一个时间块。用户说某段时间说错了/不对时调用。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "start_time": {"type": "string", "description": "开始时间 HH:MM"},
                        "end_time": {"type": "string", "description": "结束时间 HH:MM"},
                    },
                    "required": ["start_time", "end_time"],
                },
            },
        },
    ]

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        if args.startswith("add"):
            return await self._handle_add(args, ctx)
        if args.startswith("delete"):
            return await self._handle_delete(args, ctx)
        if args.startswith("list") or not args.strip():
            return await self._handle_list(ctx)
        return CommandResult.ok("系统: 用法:\n  /time add HH:MM HH:MM 活动\n  /time delete HH:MM\n  /time list")

    async def _handle_add(self, args: str, ctx: CommandContext) -> CommandResult:
        parts = args[3:].strip().split(maxsplit=2)
        if len(parts) < 3:
            return CommandResult.ok("系统: 用法 /time add HH:MM HH:MM 活动")
        start, end, activity = parts
        if not _is_time(start) or not _is_time(end):
            return CommandResult.ok("系统: 时间格式错误，使用 HH:MM")
        await ctx.time_schedule_manager.upsert(start, end, activity)
        return CommandResult.ok(
            f"系统: ✅ 已添加 {start}-{end} {activity}",
            effects=["update_sidebar"],
        )

    async def _handle_delete(self, args: str, ctx: CommandContext) -> CommandResult:
        parts = args[6:].strip().split(maxsplit=1)
        start = parts[0] if parts else ""
        if not _is_time(start):
            return CommandResult.ok("系统: 用法 /time delete HH:MM")
        end = (await _next_slot(ctx, start)) if len(parts) < 2 else parts[1]
        if not _is_time(end or ""):
            return CommandResult.ok("系统: 未找到对应时间段")
        ok = await ctx.time_schedule_manager.clear(start, end)
        if ok:
            return CommandResult.ok(
                f"系统: ✅ 已删除 {start} 所在时间块",
                effects=["update_sidebar"],
            )
        return CommandResult.ok("系统: 未找到该时间的时间块")

    async def _handle_list(self, ctx: CommandContext) -> CommandResult:
        slots = await ctx.time_schedule_manager.list_today()
        if slots:
            text = "\n".join(
                f"• {s['start_time']}-{s['end_time']} {s['activity']}"
                for s in slots
            )
            return CommandResult.ok("今日时间表:\n" + text)
        return CommandResult.ok("暂无今日时间记录。使用 /time add HH:MM HH:MM 活动 添加。")

    async def execute_tool(self, arguments: dict, ctx: CommandContext) -> dict:
        start_time = str(arguments.get("start_time", "")).strip()
        end_time = str(arguments.get("end_time", "")).strip()

        if "activity" in arguments:
            activity = str(arguments.get("activity", "")).strip()
            if not start_time or not end_time or not activity:
                return {"ok": False, "error": "缺少时间或活动信息"}
            try:
                await ctx.time_schedule_manager.upsert(start_time, end_time, activity)
                return {"ok": True, "start_time": start_time, "end_time": end_time, "activity": activity}
            except Exception as e:
                return {"ok": False, "error": str(e)}
        else:
            if not start_time or not end_time:
                return {"ok": False, "error": "缺少时间信息"}
            try:
                ok = await ctx.time_schedule_manager.clear(start_time, end_time)
                if ok:
                    return {"ok": True, "cleared": f"{start_time}-{end_time}"}
                return {"ok": False, "error": "未找到对应时间块"}
            except Exception as e:
                return {"ok": False, "error": str(e)}


def _is_time(s: str) -> bool:
    return bool(re.match(r"^\d{1,2}:\d{2}$", s))


async def _next_slot(ctx: CommandContext, start: str) -> str | None:
    """Find the next recorded timeslot after a given start time."""
    slots = await ctx.time_schedule_manager.list_today()
    for s in sorted(slots, key=lambda x: x["start_time"]):
        if s["start_time"] == start:
            return s["end_time"]
    return None
