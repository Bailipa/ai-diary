"""标签命令 — /tag"""
from .base import Command, CommandContext, CommandResult


class TagCommand(Command):
    name = "tag"
    brief = "为当前会话添加标签（/tag <名称>）"
    tool_schema = {
        "type": "function",
        "function": {
            "name": "add_tag",
            "description": "为当前会话添加标签。用户提到话题分类时调用此工具。",
            "parameters": {
                "type": "object",
                "properties": {
                    "tag": {"type": "string", "description": "标签名称，如 工作/学习/生活/健康"},
                },
                "required": ["tag"],
            },
        },
    }

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        if not args:
            return CommandResult.ok("系统: 用法 /tag <标签名称>")
        await ctx.session_manager.add_tag(args)
        await ctx.tag_manager.create_tag(args)
        return CommandResult.ok(
            f"系统: ✅ 已添加标签 '{args}'", effects=["update_sidebar"]
        )

    async def execute_tool(self, arguments: dict, ctx: CommandContext) -> dict:
        tag_name = arguments.get("tag", "").strip()
        if not tag_name:
            return {"ok": False, "error": "缺少标签名称"}
        try:
            await ctx.session_manager.add_tag(tag_name)
            await ctx.tag_manager.create_tag(tag_name)
            return {"ok": True, "tag": tag_name}
        except Exception as e:
            return {"ok": False, "error": str(e)}
