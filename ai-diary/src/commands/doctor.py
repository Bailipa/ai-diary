"""健康检查命令 — /doctor"""
from .base import Command, CommandContext, CommandResult


class DoctorCommand(Command):
    name = "doctor"
    brief = "系统健康检查"

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        if ctx.doctor_service is None:
            return CommandResult.fail(
                "DoctorService未初始化", "系统: 健康检查服务不可用。"
            )

        results = await ctx.doctor_service.check_all()

        icons = {"ok": "✓", "off": "✗"}
        labels = {
            "database": "Database",
            "config": "Config",
            "diary_dir": "Diary Dir",
            "providers": "Providers",
            "prompts": "Prompts",
        }

        lines = ["\n📋 系统健康检查："]
        for key, label in labels.items():
            r = results.get(key, {})
            ok = r.get("ok", False)
            icon = icons["ok"] if ok else icons["off"]
            msg = r.get("message", "unknown")
            lines.append(f"  {icon} {label:<12} {msg}")
            if key == "providers" and "providers" in r:
                for detail in r["providers"]:
                    lines.append(f"    └─ {detail}")

        return CommandResult.ok("\n".join(lines))
