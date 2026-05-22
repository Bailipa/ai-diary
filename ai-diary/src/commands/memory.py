"""记忆命令 — /memory"""
from .base import Command, CommandContext, CommandResult


class MemoryCommand(Command):
    name = "memory"
    brief = "语义搜索记忆（/memory search <关键词>）"

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        if ctx.memory_service is None:
            return CommandResult.fail(
                "MemoryService未初始化", "系统: 记忆服务不可用。"
            )
        if not ctx.memory_service.ready:
            return CommandResult.fail(
                "记忆服务未就绪",
                "系统: 记忆服务未就绪。请先配置 Provider 并开始对话。",
            )

        parts = args.strip().split(maxsplit=1)
        action = parts[0].lower() if parts else ""

        if action == "search":
            query = parts[1].strip() if len(parts) > 1 else ""
            if not query:
                return CommandResult.ok(
                    "系统: 用法 /memory search <关键词>"
                )
            results = await ctx.memory_service.recall(query, top_k=5)
            if not results:
                return CommandResult.ok(
                    f"系统: 未找到与「{query}」相关的记忆。"
                )
            lines = [f"搜索「{query}」的结果：", ""]
            for i, r in enumerate(results, 1):
                mem = r.get("memory", "")
                score = r.get("score", 0)
                lines.append(f"{i}. {mem} (相关度: {score:.0%})")
            return CommandResult.ok("\n".join(lines))

        elif action == "list":
            results = await ctx.memory_service.list_all()
            if not results:
                return CommandResult.ok("系统: 暂无记忆。")
            lines = [f"全部记忆（共 {len(results)} 条）：", ""]
            for i, r in enumerate(results, 1):
                mem = r.get("memory", "")
                lines.append(f"{i}. {mem}")
            return CommandResult.ok("\n".join(lines))

        else:
            return CommandResult.ok(
                "系统: 用法\n"
                "  /memory search <关键词>  — 语义搜索记忆\n"
                "  /memory list              — 列出所有记忆"
            )
