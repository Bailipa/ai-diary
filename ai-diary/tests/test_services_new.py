import pytest
import uuid
from unittest.mock import AsyncMock, MagicMock
from src.services.provider import ProviderService
from src.commands import CommandRegistry, CommandContext
from src.commands.goals import GoalAddCommand
from src.commands.countdowns import CountdownAddCommand
from src.commands.tags import TagCommand
from src.commands.session import HistoryCommand


def _make_ctx(storage=None, session_mgr=None, goal_mgr=None, cd_mgr=None, tag_mgr=None,
              llm_pool=None, prompt_engine=None, archive_mgr=None, provider_svc=None):
    return CommandContext(
        storage=storage or MagicMock(),
        session_manager=session_mgr or MagicMock(),
        goal_manager=goal_mgr or MagicMock(),
        countdown_manager=cd_mgr or MagicMock(),
        tag_manager=tag_mgr or MagicMock(),
        llm_pool=llm_pool or MagicMock(),
        prompt_engine=prompt_engine or MagicMock(),
        archive_manager=archive_mgr or MagicMock(),
        provider_service=provider_svc or MagicMock(),
        registry=MagicMock(),
    )


class TestProviderService:
    async def test_parse_input_kv_format(self):
        storage = MagicMock()
        llm_pool = MagicMock()
        svc = ProviderService(storage, llm_pool)

        result = await svc.parse_input("name=OpenAI url=https://api.openai.com/v1 key=sk-xxx model=gpt-4")
        assert result is not None
        assert result["name"] == "OpenAI"
        assert result["api_key"] == "sk-xxx"
        assert result["base_url"] == "https://api.openai.com/v1"
        assert result["model"] == "gpt-4"

    async def test_parse_input_pipe_format(self):
        storage = MagicMock()
        llm_pool = MagicMock()
        svc = ProviderService(storage, llm_pool)

        result = await svc.parse_input("DeepSeek | https://api.deepseek.com/v1 | sk-test | deepseek-chat")
        assert result is not None
        assert result["name"] == "DeepSeek"
        assert result["model"] == "deepseek-chat"

    async def test_parse_input_incomplete(self):
        storage = MagicMock()
        llm_pool = MagicMock()
        svc = ProviderService(storage, llm_pool)

        result = await svc.parse_input("only name")
        assert result is None

    async def test_parse_input_strips_suffix(self):
        storage = MagicMock()
        llm_pool = MagicMock()
        svc = ProviderService(storage, llm_pool)

        result = await svc.parse_input("name=Test url=https://api.com/v1/chat/completions key=k model=m")
        assert result["base_url"] == "https://api.com/v1"


class TestRegistryTools:
    """Test new tool calling path: execute_tool() and get_tool_schemas()."""

    async def test_execute_tool_add_goal(self):
        registry = CommandRegistry()
        registry.register(GoalAddCommand())
        goal_mgr = MagicMock()
        goal_mgr.create_goal = AsyncMock()
        ctx = _make_ctx(goal_mgr=goal_mgr)

        result = await registry.execute_tool("add_goal", {"title": "学Rust", "goal_type": "yearly"}, ctx)
        assert result["ok"] is True
        assert result["title"] == "学Rust"
        goal_mgr.create_goal.assert_called_once()

    async def test_execute_tool_add_countdown(self):
        registry = CommandRegistry()
        registry.register(CountdownAddCommand())
        cd_mgr = MagicMock()
        cd_mgr.add_countdown = AsyncMock()
        ctx = _make_ctx(cd_mgr=cd_mgr)

        result = await registry.execute_tool("add_countdown", {"title": "春节", "target_date": "2026-12-25"}, ctx)
        assert result["ok"] is True
        assert result["title"] == "春节"
        cd_mgr.add_countdown.assert_called_once()

    async def test_execute_tool_add_tag(self):
        registry = CommandRegistry()
        registry.register(TagCommand())
        session_mgr = MagicMock()
        session_mgr.add_tag = AsyncMock()
        tag_mgr = MagicMock()
        tag_mgr.create_tag = AsyncMock()
        ctx = _make_ctx(session_mgr=session_mgr, tag_mgr=tag_mgr)

        result = await registry.execute_tool("add_tag", {"tag": "工作"}, ctx)
        assert result["ok"] is True
        assert result["tag"] == "工作"

    async def test_execute_tool_unknown(self):
        registry = CommandRegistry()
        ctx = _make_ctx()

        result = await registry.execute_tool("nonexistent", {}, ctx)
        assert result["ok"] is False
        assert "未知工具" in result["error"]

    async def test_get_tool_schemas(self):
        registry = CommandRegistry()
        registry.register(GoalAddCommand())
        registry.register(TagCommand())

        schemas = registry.get_tool_schemas()
        names = [s["function"]["name"] for s in schemas]
        assert "add_goal" in names
        assert "add_tag" in names

    async def test_execute_tool_missing_required(self):
        registry = CommandRegistry()
        registry.register(GoalAddCommand())
        ctx = _make_ctx()

        result = await registry.execute_tool("add_goal", {"goal_type": "yearly"}, ctx)
        assert result["ok"] is False

    async def test_get_tool_schemas_empty(self):
        registry = CommandRegistry()
        schemas = registry.get_tool_schemas()
        assert schemas == []

    async def test_confirmation_flags(self):
        registry = CommandRegistry()
        registry.register(GoalAddCommand())
        registry.register(TagCommand())

        goal_cmd = registry._find_by_tool_name("add_goal")
        tag_cmd = registry._find_by_tool_name("add_tag")
        assert goal_cmd.requires_confirmation is True
        assert tag_cmd.requires_confirmation is False
