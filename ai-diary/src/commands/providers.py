"""Provider管理命令 — /provider add/list/delete/enable/test"""
from .base import Command, CommandContext, CommandResult


class ProviderCommand(Command):
    name = "provider"
    brief = "管理LLM Provider（add|list|delete|enable|test）"

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        sub_parts = args.split(maxsplit=1)
        sub_cmd = sub_parts[0].lower() if sub_parts else ""
        sub_args = sub_parts[1] if len(sub_parts) > 1 else ""

        if sub_cmd == "add":
            return CommandResult.ok(
                "\n=== 添加LLM Provider ===\n\n"
                "格式: name=名称 url=API地址 key=密钥 model=模型名\n\n"
                "常用示例：\n"
                "  OpenAI:  url=https://api.openai.com/v1         model=gpt-4o-mini\n"
                "  DeepSeek: url=https://api.deepseek.com/v1        model=deepseek-chat\n"
                "  火山方舟: url=https://ark.cn-beijing.volces.com/api/v3   model=deepseek-r1-250528\n"
                "  Ollama:   url=http://localhost:11434/v1          model=qwen2.5\n\n"
                "也可以简写为: 名称 | API地址 | 密钥 | 模型名\n",
                effects=["await_provider_input"],
            )

        elif sub_cmd == "list":
            all_providers = await ctx.provider_service.list_providers()
            if not all_providers:
                return CommandResult.ok("系统: 没有配置的Provider。使用 /provider add 添加。")
            lines = []
            for p in all_providers:
                status = "✓ 启用" if p.get("is_active") else "✗ 禁用"
                q = p.get("quota_remaining")
                quota = f"配额: {q}" if q is not None else "配额: 无限制"
                lines.append(
                    f"• [{p['priority']}] {p['name']} ({p['model']}) - {status} - {quota}"
                )
            return CommandResult.ok("Provider列表:\n" + "\n".join(lines))

        elif sub_cmd == "delete":
            if not sub_args:
                return CommandResult.ok("系统: 用法 /provider delete <name>")
            deleted = await ctx.provider_service.delete_provider(sub_args)
            return CommandResult.ok(
                f"系统: {'已删除' if deleted else '未找到'}Provider '{sub_args}'"
            )

        elif sub_cmd == "enable":
            if not sub_args:
                return CommandResult.ok("系统: 用法 /provider enable <name>")
            enabled = await ctx.provider_service.enable_provider(sub_args)
            return CommandResult.ok(
                f"系统: {'✅ 已重新启用' if enabled else '未找到'}Provider '{sub_args}'"
            )

        elif sub_cmd == "test":
            result = await ctx.provider_service.test_provider()
            p = result.get("provider", {})
            if result["ok"]:
                return CommandResult.ok(
                    f"系统: ✅ 测试成功！\n"
                    f"Provider: {p.get('name', '')} ({p.get('model', '')})\n"
                    f"URL: {p.get('base_url', '')}\n"
                    f"响应: {result['result'][:200]}"
                )
            else:
                err_msg = result.get("error", "未知错误")
                return CommandResult.ok(
                    f"系统: ❌ 测试失败\n"
                    f"Provider: {p.get('name', '')}\n"
                    f"Model: {p.get('model', '')}\n"
                    f"URL: {p.get('base_url', '')}\n"
                    f"错误: {err_msg}",
                    classes="error-msg",
                )

        else:
            return CommandResult.ok(
                "系统: 可用子命令: add / list / delete / enable / test\n示例: /provider add"
            )
