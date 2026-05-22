"""Registry 测试 — 注册、解析、help、工具生成"""
import pytest
from unittest.mock import MagicMock, AsyncMock

from src.commands import CommandRegistry, CommandResult
from src.commands.goals import GoalAddCommand, GoalsListCommand
from src.commands.countdowns import CountdownAddCommand
from src.commands.tags import TagCommand
from conftest import make_command_context, mock_llm_pool


class TestRegistryRegistration:
    async def test_register_and_get(self):
        reg = CommandRegistry()
        reg.register(GoalAddCommand())
        cmd = reg.get("goal")
        assert cmd is not None
        assert cmd.name == "goal"

    async def test_register_all(self):
        reg = CommandRegistry()
        reg.register_all([GoalAddCommand(), TagCommand()])
        assert reg.get("goal") is not None
        assert reg.get("tag") is not None

    async def test_get_unknown(self):
        reg = CommandRegistry()
        assert reg.get("nonexistent") is None


class TestRegistryExecution:
    async def test_execute_known_command(self):
        reg = CommandRegistry()
        goal_mgr = MagicMock()
        goal_mgr.create_goal = AsyncMock()
        reg.register(GoalAddCommand())
        ctx = make_command_context(goal_mgr=goal_mgr, registry=reg)

        result = await reg.execute("/goal add 学Rust", ctx)
        assert "已添加" in result.messages[0]["text"]

    async def test_execute_unknown_command(self):
        reg = CommandRegistry()
        ctx = make_command_context(registry=reg)

        result = await reg.execute("/nonexistent arg", ctx)
        assert "未知命令" in result.messages[0]["text"]


class TestRegistryParse:
    async def test_parse_basic(self):
        name, args = CommandRegistry.parse("/goal add 学Rust")
        assert name == "goal"
        assert args == "add 学Rust"

    async def test_parse_no_args(self):
        name, args = CommandRegistry.parse("/help")
        assert name == "help"
        assert args == ""

    async def test_parse_lowercase(self):
        name, args = CommandRegistry.parse("/Goal Add Rust")
        assert name == "goal"


class TestRegistryTools:
    async def test_get_tool_schemas(self, full_registry):
        schemas = full_registry.get_tool_schemas()
        names = {s["function"]["name"] for s in schemas}
        assert "add_goal" in names
        assert "add_countdown" in names
        assert "add_tag" in names
        assert "view_history" in names

    async def test_get_tool_schemas_empty(self):
        reg = CommandRegistry()
        assert reg.get_tool_schemas() == []

    async def test_execute_tool_success(self, full_registry):
        goal_mgr = MagicMock()
        goal_mgr.create_goal = AsyncMock()
        ctx = make_command_context(goal_mgr=goal_mgr, registry=full_registry)

        result = await full_registry.execute_tool("add_goal", {"title": "test", "goal_type": "yearly"}, ctx)
        assert result["ok"] is True

    async def test_execute_tool_unknown(self, full_registry):
        ctx = make_command_context(registry=full_registry)
        result = await full_registry.execute_tool("nonexistent", {}, ctx)
        assert result["ok"] is False
        assert "未知工具" in result["error"]

    async def test_find_by_tool_name(self, full_registry):
        cmd = full_registry._find_by_tool_name("add_goal")
        assert cmd is not None
        assert cmd.name == "goal"

    async def test_find_by_tool_name_not_found(self, full_registry):
        cmd = full_registry._find_by_tool_name("nonexistent")
        assert cmd is None


class TestRegistryHelpText:
    async def test_help_includes_registered(self, full_registry):
        text = full_registry.help_text()
        assert "/goal" in text
        assert "/goals" in text
        assert "/tag" in text

    async def test_help_includes_keybindings(self, full_registry):
        text = full_registry.help_text()
        assert "Ctrl+G" in text
        assert "Ctrl+Q" in text
