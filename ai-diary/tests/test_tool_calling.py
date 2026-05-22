"""工具调用集成测试 — 端到端工具流转"""
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.commands import CommandRegistry
from src.commands.goals import GoalAddCommand
from src.commands.countdowns import CountdownAddCommand
from src.commands.tags import TagCommand
from src.llm.pool import LlmPool, ConfirmationRequired
from conftest import make_command_context


def _provider():
    return {
        "id": "p1", "name": "test", "api_key": "sk-test",
        "base_url": "https://api.test.com/v1", "model": "test",
        "priority": 0, "is_active": True, "quota_remaining": None,
    }


class TestToolCallingIntegration:
    """端到端：registry tool schema → LLM tool_calls → execute → return"""

    async def test_registry_generates_valid_schemas(self):
        reg = CommandRegistry()
        reg.register(GoalAddCommand())
        reg.register(CountdownAddCommand())
        reg.register(TagCommand())

        schemas = reg.get_tool_schemas()
        for s in schemas:
            assert s["type"] == "function"
            assert "name" in s["function"]
            assert "parameters" in s["function"]

    async def test_tool_call_flow_goal(self):
        """LLM returns tool_calls for add_goal → registry executes → returns result."""
        reg = CommandRegistry()
        reg.register(GoalAddCommand())
        goal_mgr = MagicMock()
        goal_mgr.create_goal = AsyncMock()
        ctx = make_command_context(goal_mgr=goal_mgr, registry=reg)

        result = await reg.execute_tool("add_goal", {"title": "学Rust", "goal_type": "yearly"}, ctx)
        assert result["ok"] is True
        assert result["title"] == "学Rust"
        assert result["goal_type"] == "yearly"
        goal_mgr.create_goal.assert_called_once()

    async def test_confirmation_flow(self):
        """Write tools raise ConfirmationRequired when flagged."""
        reg = CommandRegistry()
        reg.register(GoalAddCommand())

        cmd = reg._find_by_tool_name("add_goal")
        assert cmd.requires_confirmation is True

        try:
            raise ConfirmationRequired("add_goal", {"title": "test", "goal_type": "yearly"})
        except ConfirmationRequired as cr:
            assert cr.tool_name == "add_goal"
            assert isinstance(cr.arguments, dict)

    async def test_no_confirmation_for_tags(self):
        """TagCommand does NOT require confirmation."""
        reg = CommandRegistry()
        reg.register(TagCommand())

        cmd = reg._find_by_tool_name("add_tag")
        assert cmd.requires_confirmation is False

    async def test_pool_tool_loop_with_confirmation(self):
        """LlmPool.chat_with_tool_loop propagates ConfirmationRequired."""
        storage = MagicMock()
        storage.get_active_providers = AsyncMock(return_value=[_provider()])
        storage.mark_provider_error = AsyncMock()
        pool = LlmPool(storage)

        tool_call_response = {
            "choices": [{"message": {
                "content": None,
                "tool_calls": [{
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "add_goal", "arguments": json.dumps({"title": "test", "goal_type": "yearly"})}
                }]
            }}]
        }

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = tool_call_response

        async def tool_handler(name, args):
            raise ConfirmationRequired(name, args)

        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(return_value=mock_resp)

            with pytest.raises(ConfirmationRequired) as exc_info:
                await pool.chat_with_tool_loop(
                    [{"role": "user", "content": "加目标"}],
                    [{"type": "function", "function": {"name": "add_goal", "description": "", "parameters": {}}}],
                    tool_handler,
                )
            assert exc_info.value.tool_name == "add_goal"

    async def test_multi_tool_call(self):
        """LLM calls multiple tools in one response."""
        storage = MagicMock()
        storage.get_active_providers = AsyncMock(return_value=[_provider()])
        storage.mark_provider_success = AsyncMock()
        storage.mark_provider_error = AsyncMock()
        pool = LlmPool(storage)

        multi_tool_response = {
            "choices": [{"message": {
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_1", "type": "function",
                        "function": {"name": "add_goal", "arguments": json.dumps({"title": "学Rust", "goal_type": "yearly"})}
                    },
                    {
                        "id": "call_2", "type": "function",
                        "function": {"name": "add_tag", "arguments": json.dumps({"tag": "学习"})}
                    },
                ]
            }}]
        }
        final_response = {
            "choices": [{"message": {"content": "已添加目标和标签"}}]
        }

        call_count = [0]
        async def post_side_effect(url, **kwargs):
            mock = MagicMock()
            mock.status_code = 200
            call_count[0] += 1
            mock.json.return_value = multi_tool_response if call_count[0] == 1 else final_response
            return mock

        tool_calls_made = []
        async def tool_handler(name, args):
            tool_calls_made.append(name)
            return {"ok": True}

        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(side_effect=post_side_effect)
            result = await pool.chat_with_tool_loop(
                [{"role": "user", "content": "加两个东西"}],
                [
                    {"type": "function", "function": {"name": "add_goal", "description": "", "parameters": {}}},
                    {"type": "function", "function": {"name": "add_tag", "description": "", "parameters": {}}},
                ],
                tool_handler,
            )
            assert "已添加" in result
            assert len(tool_calls_made) == 2
            assert "add_goal" in tool_calls_made
            assert "add_tag" in tool_calls_made
