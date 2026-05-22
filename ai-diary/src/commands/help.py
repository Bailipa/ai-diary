"""帮助命令"""
from .base import Command, CommandContext, CommandResult


class HelpCommand(Command):
    name = "help"
    brief = "显示帮助信息"

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        text = ctx.registry.help_text()
        return CommandResult.ok(text=text)
