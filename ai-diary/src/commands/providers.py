"""Provider管理命令 — /provider add/list/delete/enable/test"""
import uuid
from .base import Command, CommandContext, CommandResult


class ProviderCommand(Command):
    name = "provider"
    brief = "管理LLM Provider（add|list|delete|enable|test）"
    _extra_tool_schemas = [{
        "type": "function",
        "function": {
            "name": "add_provider",
            "description": "添加一个新的 LLM Provider。先测试连通性，通过后才保存。用户提供 url、key、model 等信息时调用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "显示名称，如'DeepSeek'"},
                    "api_key": {"type": "string", "description": "API密钥"},
                    "base_url": {"type": "string", "description": "API地址，如 https://api.deepseek.com/v1"},
                    "model": {"type": "string", "description": "模型名，如 deepseek-chat"},
                },
                "required": ["name", "api_key", "base_url", "model"],
            },
        },
    }]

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

    async def execute_tool(self, arguments: dict, ctx: CommandContext) -> dict:
        name = arguments.get("name", "").strip()
        api_key = arguments.get("api_key", "").strip()
        base_url = arguments.get("base_url", "").strip()
        model = arguments.get("model", "").strip()

        if not all([name, api_key, base_url, model]):
            return {"ok": False, "error": "缺少必要信息（name/api_key/base_url/model）"}

        base_url = base_url.rstrip("/")
        if base_url.endswith("/chat/completions"):
            base_url = base_url[:-len("/chat/completions")]

        test = await ctx.provider_service.test_connection(base_url, api_key, model)
        if not test.get("ok"):
            return {"ok": False, "error": f"连通性测试失败: {test.get('error', '未知错误')}"}

        provider = {
            "id": str(uuid.uuid4()),
            "name": name,
            "api_key": api_key,
            "base_url": base_url,
            "model": model,
            "priority": 0,
            "is_active": True,
            "quota_remaining": None,
        }
        result = await ctx.provider_service.add_provider(provider)
        if result.get("ok"):
            return {"ok": True, "name": name, "model": model, "tested": True}
        return {"ok": False, "error": result.get("error", "添加失败")}
