"""消息编辑命令 — /edit"""
from .base import Command, CommandContext, CommandResult


class EditCommand(Command):
    name = "edit"
    brief = "编辑/删除/重试消息（/edit [delete N|retry N|N \"新内容\"]）"

    async def execute(self, args: str, ctx: CommandContext) -> CommandResult:
        session = await ctx.session_manager.get_current_session()
        if not session:
            return CommandResult.fail("没有活跃会话", "系统: 当前没有活跃会话。")

        messages = session.get("messages", [])
        if not messages:
            return CommandResult.fail("没有消息", "系统: 当前会话没有任何消息。")

        parts = args.strip().split(maxsplit=1)
        if not parts or not parts[0]:
            return CommandResult.ok(
                "系统: 用法 /edit N [新内容]、/edit delete N、/edit retry N"
            )

        first = parts[0].strip()

        if first == "delete":
            return await self._handle_delete(args, ctx, session)
        elif first == "retry":
            return await self._handle_retry(args, ctx, session)
        elif first.isdigit():
            return await self._handle_replace(args, ctx, session)
        else:
            return CommandResult.ok(
                "系统: 用法 /edit N [新内容]、/edit delete N、/edit retry N"
            )

    async def _handle_replace(self, args: str, ctx: CommandContext, session: dict) -> CommandResult:
        parts = args.split(maxsplit=1)
        n = int(parts[0])
        new_content = parts[1].strip().strip('"').strip("'") if len(parts) > 1 else ""

        messages = session["messages"]
        idx = n - 1

        if idx < 0 or idx >= len(messages):
            return CommandResult.fail("索引超出范围",
                f"系统: 消息索引 {n} 超出范围（共 {len(messages)} 条消息）。")

        if not new_content:
            return CommandResult.fail("缺少新内容",
                f"系统: 请输入新内容。用法 /edit {n} \"新内容\"")

        messages[idx]["content"] = new_content
        await ctx.storage.update_session(session)

        return CommandResult.ok(
            f"系统: 已更新第 {n} 条消息。",
            effects=["rebuild_chat", "update_sidebar"],
        )

    async def _handle_delete(self, args: str, ctx: CommandContext, session: dict) -> CommandResult:
        parts = args.split(maxsplit=1)
        if len(parts) < 2:
            return CommandResult.ok("系统: 用法 /edit delete N")
        sub_args = parts[1].strip()
        if not sub_args.isdigit():
            return CommandResult.ok("系统: 用法 /edit delete N")
        n = int(sub_args)

        messages = session["messages"]
        idx = n - 1

        if idx < 0 or idx >= len(messages):
            return CommandResult.fail("索引超出范围",
                f"系统: 消息索引 {n} 超出范围（共 {len(messages)} 条消息）。")

        removed = messages[idx:]
        session["messages"] = messages[:idx]
        await ctx.storage.update_session(session)

        role_labels = [("你" if m["role"] == "user" else "AI") for m in removed]
        detail = " → ".join(role_labels)
        return CommandResult.ok(
            f"系统: 已删除第 {n} 条及之后共 {len(removed)} 条消息（{detail}）。",
            effects=["rebuild_chat", "update_sidebar"],
        )

    async def _handle_retry(self, args: str, ctx: CommandContext, session: dict) -> CommandResult:
        parts = args.split(maxsplit=1)
        if len(parts) < 2:
            return CommandResult.ok("系统: 用法 /edit retry N")
        sub_args = parts[1].strip()
        if not sub_args.isdigit():
            return CommandResult.ok("系统: 用法 /edit retry N")
        n = int(sub_args)

        messages = session["messages"]
        idx = n - 1

        if idx < 0 or idx >= len(messages):
            return CommandResult.fail("索引超出范围",
                f"系统: 消息索引 {n} 超出范围（共 {len(messages)} 条消息）。")

        trigger = messages[idx]
        if trigger["role"] != "user":
            return CommandResult.fail("只能从用户消息重试",
                f"系统: 第 {n} 条消息不是用户发送的，无法从此处重新生成。")

        trigger_content = trigger["content"]
        history = messages[:idx]
        session["messages"] = history
        await ctx.storage.update_session(session)

        try:
            context = {
                "today": "",
            }
            if ctx.prompt_engine:
                llm_messages = ctx.prompt_engine.build_messages(
                    trigger_content, history, context
                )
            else:
                system_msg = [{"role": "system", "content": "你是一个日记助手。"}]
                llm_messages = system_msg + history + [
                    {"role": "user", "content": trigger_content}
                ]

            response = await ctx.llm_pool.chat(llm_messages)

            await ctx.session_manager.add_message("user", trigger_content)
            await ctx.session_manager.add_message("assistant", response)
        except Exception as e:
            await ctx.session_manager.add_message("user", trigger_content)
            return CommandResult.fail(
                str(e),
                f"系统: AI 重新生成失败 - {str(e)[:120]}。已保留用户消息。",
            )

        return CommandResult.ok(
            f"系统: 已从第 {n} 条消息重新生成 AI 回复。",
            effects=["rebuild_chat", "update_sidebar"],
        )
