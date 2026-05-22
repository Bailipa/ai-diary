import json
from typing import Optional, Iterable

from .base import Command, CommandContext, CommandResult


class CommandRegistry:
    """命令注册表 — 一处注册，统一分发用户命令和AI工具调用。"""

    def __init__(self):
        self._commands: dict[str, Command] = {}

    def register(self, command: Command):
        self._commands[command.name] = command

    def register_all(self, commands: Iterable[Command]):
        for cmd in commands:
            self.register(cmd)

    def get(self, name: str) -> Optional[Command]:
        return self._commands.get(name)

    def _find_by_tool_name(self, tool_name: str) -> Optional[Command]:
        """根据工具函数名查找命令。"""
        for cmd in self._commands.values():
            for schema in cmd.get_tool_schemas():
                if schema.get("function", {}).get("name") == tool_name:
                    return cmd
        return None

    @staticmethod
    def parse(cmd_line: str) -> tuple[str, str]:
        """将 "/command args" 解析为 ("command", "args")"""
        parts = cmd_line.split(maxsplit=1)
        name = parts[0].lstrip("/").lower()
        args = parts[1] if len(parts) > 1 else ""
        return name, args

    async def execute(self, cmd_line: str, ctx: CommandContext) -> CommandResult:
        """执行用户输入的 /command"""
        name, args = self.parse(cmd_line)
        cmd = self.get(name)
        if cmd is None:
            return CommandResult.ok(
                f"系统: 未知命令 '/{name}'。输入 /help 查看可用命令。"
            )
        return await cmd.execute(args, ctx)

    def get_tool_schemas(self) -> list[dict]:
        """生成所有AI可调用工具的 OpenAI function definitions。"""
        schemas = []
        for cmd in self._commands.values():
            schemas.extend(cmd.get_tool_schemas())
        return schemas

    async def execute_tool(self, tool_name: str, arguments: dict, ctx: CommandContext) -> dict:
        """执行AI工具调用。返回 {"ok": True/False, ...}"""
        cmd = self._find_by_tool_name(tool_name)
        if cmd is None:
            return {"ok": False, "error": f"未知工具: {tool_name}"}
        try:
            return await cmd.execute_tool(arguments, ctx)
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def help_text(self) -> str:
        lines = ["\n📋 可用命令："]
        for cmd in sorted(self._commands.values(), key=lambda c: c.name):
            lines.append(f"  /{cmd.name:<20} - {cmd.brief}")
        lines.append("  Ctrl+G              - 归档当前会话")
        lines.append("  Ctrl+Q              - 退出")
        return "\n".join(lines)
