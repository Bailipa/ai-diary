"""目标命令 — /goal, /goals"""
from .base import Command, CommandContext, CommandResult

_GOAL_TYPES = {"yearly": "年度", "monthly": "月度", "habit": "习惯", "okr": "OKR"}

_TYPE_LABELS = {"yearly": "年度目标", "monthly": "月度目标", "habit": "习惯", "okr": "OKR"}


def _parse_goal_title(args: str) -> tuple[str, str]:
    """Parse "/goal add [type] <title>" into (goal_type, title)."""
    if args.startswith("add "):
        sub_args = args[4:].strip()
    elif args == "add":
        return "yearly", ""
    else:
        sub_args = args.strip()
    if not sub_args:
        return "yearly", ""
    parts = sub_args.split(maxsplit=1)
    if parts[0] in _GOAL_TYPES and len(parts) > 1:
        return parts[0], parts[1].strip()
    if parts[0] in _GOAL_TYPES:
        return "yearly", ""
    return "yearly", sub_args.strip()


class GoalAddCommand(Command):
    name = "goal"
    brief = "添加/删除目标（/goal add [type] <标题> | /goal delete <标题>）"
    requires_confirmation = True
    tool_schema = {
        "type": "function",
        "function": {
            "name": "add_goal",
            "description": "添加一个目标。用户表达目标意图时调用此工具，不追问确认、不输出解释文字，直接调用。标题使用用户原话中的关键词，去除'的''了'等虚词，不超过15个字。",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "目标名称"},
                    "goal_type": {
                        "type": "string",
                        "enum": ["yearly", "monthly", "habit", "okr"],
                        "description": "目标类型：yearly=年度目标，monthly=月度目标，habit=习惯，okr=OKR",
                    },
                    "description": {"type": "string", "description": "目标描述（可选）"},
                },
                "required": ["title", "goal_type"],
            },
        },
    }
    _extra_tool_schemas = [{
        "type": "function",
        "function": {
            "name": "delete_goal",
            "description": "删除一个目标。用户明确说删除/移除某个目标时调用此工具。不追问确认，不输出解释文字。",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "要删除的目标标题关键词"},
                },
                "required": ["title"],
            },
        },
    }]

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        if args.startswith("delete"):
            sub_args = args[6:].strip()
            if not sub_args:
                return CommandResult.ok("系统: 用法 /goal delete <标题>")
            try:
                ok = await ctx.goal_manager.delete_goal(sub_args)
                if ok:
                    return CommandResult.ok(
                        f"系统: ✅ 已删除目标 '{sub_args}'",
                        effects=["update_sidebar"],
                    )
                return CommandResult.ok(f"系统: 未找到匹配的目标 '{sub_args}'")
            except Exception as e:
                return CommandResult.fail(str(e), f"系统: 删除失败 - {e}")

        if not args.startswith("add"):
            return CommandResult.ok("系统: 用法:\n  /goal add [yearly|monthly|habit|okr] <标题>\n  /goal delete <标题>")

        goal_type, title = _parse_goal_title(args)
        if not title:
            return CommandResult.ok("系统: 用法 /goal add [yearly|monthly|habit|okr] <标题>")

        try:
            await ctx.goal_manager.create_goal(title, goal_type)
        except Exception as e:
            return CommandResult.fail(str(e), f"系统: 添加失败 - {e}")

        label = _TYPE_LABELS.get(goal_type, "目标")
        return CommandResult.ok(
            f"系统: ✅ 已添加{label} '{title}'", effects=["update_sidebar"]
        )

    async def execute_tool(self, arguments: dict, ctx: CommandContext) -> dict:
        # Determine which tool was called by checking arguments shape
        if "goal_type" not in arguments or "title" in arguments and len(arguments) == 1:
            return await self._execute_delete_tool(arguments, ctx)
        return await self._execute_add_tool(arguments, ctx)

    async def _execute_add_tool(self, arguments: dict, ctx: CommandContext) -> dict:
        title = arguments.get("title", "").strip()
        goal_type = arguments.get("goal_type", "yearly")
        description = arguments.get("description", "")
        if not title:
            return {"ok": False, "error": "缺少目标名称"}
        if goal_type not in _GOAL_TYPES:
            return {"ok": False, "error": f"不支持的目标类型: {goal_type}"}
        try:
            await ctx.goal_manager.create_goal(title, goal_type, description)
            label = _TYPE_LABELS.get(goal_type, "目标")
            return {
                "ok": True,
                "title": title,
                "goal_type": goal_type,
                "label": label,
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    async def _execute_delete_tool(self, arguments: dict, ctx: CommandContext) -> dict:
        title = arguments.get("title", "").strip()
        if not title:
            return {"ok": False, "error": "缺少要删除的标题"}
        try:
            ok = await ctx.goal_manager.delete_goal(title)
            if ok:
                return {"ok": True, "deleted": title}
            return {"ok": False, "error": f"未找到 '{title}'"}
        except Exception as e:
            return {"ok": False, "error": str(e)}


class GoalsListCommand(Command):
    name = "goals"
    brief = "查看所有目标"

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        try:
            goals = await ctx.goal_manager.list_goals()
        except Exception:
            goals = []
        if goals:
            text = "\n".join(
                [
                    f"• [{_TYPE_LABELS.get(g['goal_type'], g['goal_type'])}] {g['title']} - 进度 {g['progress']}% ({g.get('status', '')})"
                    for g in goals
                ]
            )
            return CommandResult.ok("目标:\n" + text)
        return CommandResult.ok("暂无目标。使用 /goal add [yearly|monthly|habit|okr] <标题> 添加目标。")
