"""命令层测试 — 每个命令的 execute() / execute_tool() / tool_schema"""
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from src.commands.goals import GoalAddCommand, GoalsListCommand
from src.commands.countdowns import CountdownAddCommand, CountdownsListCommand
from src.commands.tags import TagCommand
from src.commands.session import HistoryCommand
from src.commands.search import SearchCommand
from src.commands.edit import EditCommand
from src.commands.base import CommandResult
from conftest import make_command_context


class TestGoalAddCommand:
    """/goal add 命令"""

    async def test_execute_yearly_default(self):
        cmd = GoalAddCommand()
        goal_mgr = MagicMock()
        goal_mgr.create_goal = AsyncMock()
        ctx = make_command_context(goal_mgr=goal_mgr)

        result = await cmd.execute("add 学Rust", ctx)
        assert "已添加" in result.messages[0]["text"]
        assert "学Rust" in result.messages[0]["text"]
        goal_mgr.create_goal.assert_called_once_with("学Rust", "yearly")

    async def test_execute_monthly(self):
        cmd = GoalAddCommand()
        goal_mgr = MagicMock()
        goal_mgr.create_goal = AsyncMock()
        ctx = make_command_context(goal_mgr=goal_mgr)

        result = await cmd.execute("add monthly 每天跑步", ctx)
        assert "已添加月度目标" in result.messages[0]["text"]
        goal_mgr.create_goal.assert_called_once_with("每天跑步", "monthly")

    async def test_execute_habit(self):
        cmd = GoalAddCommand()
        goal_mgr = MagicMock()
        goal_mgr.create_goal = AsyncMock()
        ctx = make_command_context(goal_mgr=goal_mgr)

        result = await cmd.execute("add habit 早起", ctx)
        assert "已添加习惯" in result.messages[0]["text"]

    async def test_execute_okr(self):
        cmd = GoalAddCommand()
        goal_mgr = MagicMock()
        goal_mgr.create_goal = AsyncMock()
        ctx = make_command_context(goal_mgr=goal_mgr)

        result = await cmd.execute("add okr Q2上线", ctx)
        assert "已添加OKR" in result.messages[0]["text"]
        goal_mgr.create_goal.assert_called_once_with("Q2上线", "okr")

    async def test_execute_no_args(self):
        cmd = GoalAddCommand()
        ctx = make_command_context()

        result = await cmd.execute("add", ctx)
        assert "用法" in result.messages[0]["text"]

    async def test_execute_not_add(self):
        cmd = GoalAddCommand()
        ctx = make_command_context()

        result = await cmd.execute("list", ctx)
        assert "用法" in result.messages[0]["text"]

    async def test_tool_schema_present(self):
        cmd = GoalAddCommand()
        assert cmd.tool_schema is not None
        assert cmd.tool_schema["function"]["name"] == "add_goal"
        assert "title" in cmd.tool_schema["function"]["parameters"]["required"]
        assert "goal_type" in cmd.tool_schema["function"]["parameters"]["required"]

    async def test_requires_confirmation(self):
        cmd = GoalAddCommand()
        assert cmd.requires_confirmation is True

    async def test_execute_tool_success(self):
        cmd = GoalAddCommand()
        goal_mgr = MagicMock()
        goal_mgr.create_goal = AsyncMock()
        ctx = make_command_context(goal_mgr=goal_mgr)

        result = await cmd.execute_tool({"title": "学Rust", "goal_type": "yearly"}, ctx)
        assert result["ok"] is True
        assert result["title"] == "学Rust"

    async def test_execute_tool_missing_title(self):
        cmd = GoalAddCommand()
        ctx = make_command_context()

        result = await cmd.execute_tool({"goal_type": "yearly"}, ctx)
        assert result["ok"] is False

    async def test_execute_tool_bad_type(self):
        cmd = GoalAddCommand()
        ctx = make_command_context()

        result = await cmd.execute_tool({"title": "test", "goal_type": "invalid"}, ctx)
        assert result["ok"] is False

    async def test_sidebar_effect(self):
        cmd = GoalAddCommand()
        goal_mgr = MagicMock()
        goal_mgr.create_goal = AsyncMock()
        ctx = make_command_context(goal_mgr=goal_mgr)

        result = await cmd.execute("add yearly 跑步", ctx)
        assert "update_sidebar" in result.effects


class TestCountdownAddCommand:
    """/countdown add 命令"""

    async def test_execute_add(self):
        cmd = CountdownAddCommand()
        cd_mgr = MagicMock()
        cd_mgr.add_countdown = AsyncMock()
        ctx = make_command_context(cd_mgr=cd_mgr)

        result = await cmd.execute("add 春节 2026-12-25", ctx)
        assert "已添加倒数日" in result.messages[0]["text"]
        assert "春节" in result.messages[0]["text"]

    async def test_execute_bad_date(self):
        cmd = CountdownAddCommand()
        ctx = make_command_context()

        result = await cmd.execute("add foo bar", ctx)
        assert "日期格式错误" in result.messages[0]["text"]

    async def test_execute_missing_date(self):
        cmd = CountdownAddCommand()
        ctx = make_command_context()

        result = await cmd.execute("add 春节", ctx)
        assert "标题和日期" in result.messages[0]["text"]

    async def test_tool_schema(self):
        cmd = CountdownAddCommand()
        assert cmd.tool_schema["function"]["name"] == "add_countdown"

    async def test_requires_confirmation(self):
        cmd = CountdownAddCommand()
        assert cmd.requires_confirmation is True

    async def test_execute_tool_success(self):
        cmd = CountdownAddCommand()
        cd_mgr = MagicMock()
        cd_mgr.add_countdown = AsyncMock()
        ctx = make_command_context(cd_mgr=cd_mgr)

        result = await cmd.execute_tool({"title": "春节", "target_date": "2026-12-25"}, ctx)
        assert result["ok"] is True

    async def test_execute_tool_bad_date(self):
        cmd = CountdownAddCommand()
        ctx = make_command_context()

        result = await cmd.execute_tool({"title": "test", "target_date": "not-a-date"}, ctx)
        assert result["ok"] is False

    async def test_execute_tool_missing_fields(self):
        cmd = CountdownAddCommand()
        ctx = make_command_context()

        result = await cmd.execute_tool({"title": "test"}, ctx)
        assert result["ok"] is False


class TestTagCommand:
    """/tag 命令"""

    async def test_execute(self):
        cmd = TagCommand()
        session_mgr = MagicMock()
        session_mgr.add_tag = AsyncMock()
        tag_mgr = MagicMock()
        tag_mgr.create_tag = AsyncMock()
        ctx = make_command_context(session_mgr=session_mgr, tag_mgr=tag_mgr)

        result = await cmd.execute("工作", ctx)
        assert "已添加标签" in result.messages[0]["text"]
        assert "工作" in result.messages[0]["text"]

    async def test_tool_schema(self):
        cmd = TagCommand()
        assert cmd.tool_schema["function"]["name"] == "add_tag"

    async def test_no_confirmation(self):
        cmd = TagCommand()
        assert cmd.requires_confirmation is False

    async def test_execute_tool(self):
        cmd = TagCommand()
        session_mgr = MagicMock()
        session_mgr.add_tag = AsyncMock()
        tag_mgr = MagicMock()
        tag_mgr.create_tag = AsyncMock()
        ctx = make_command_context(session_mgr=session_mgr, tag_mgr=tag_mgr)

        result = await cmd.execute_tool({"tag": "工作"}, ctx)
        assert result["ok"] is True
        assert result["tag"] == "工作"


class TestHistoryCommand:
    """/history 命令"""

    async def test_execute_empty(self):
        cmd = HistoryCommand()
        storage = MagicMock()
        storage.get_distinct_diary_dates = AsyncMock(return_value=["2026-05-20", "2026-05-19"])
        ctx = make_command_context(storage=storage)

        result = await cmd.execute("", ctx)
        assert "2026-05-20" in result.messages[0]["text"]

    async def test_tool_schema(self):
        cmd = HistoryCommand()
        assert cmd.tool_schema["function"]["name"] == "view_history"


class TestNonToolCommands:
    """Commands without tool_schema should not be AI-callable."""

    async def test_goals_list_no_tool(self):
        cmd = GoalsListCommand()
        assert cmd.tool_schema is None

    async def test_countdowns_list_no_tool(self):
        cmd = CountdownsListCommand()
        assert cmd.tool_schema is None

    async def test_search_no_tool(self):
        cmd = SearchCommand()
        assert cmd.tool_schema is None

    async def test_edit_no_tool(self):
        cmd = EditCommand()
        assert cmd.tool_schema is None


class TestGoalTypeParsing:
    """测试 _parse_goal_title 辅助函数"""

    async def test_all_types(self):
        from src.commands.goals import _parse_goal_title
        assert _parse_goal_title("add 学Rust") == ("yearly", "学Rust")
        assert _parse_goal_title("add yearly 学Rust") == ("yearly", "学Rust")
        assert _parse_goal_title("add monthly 跑步") == ("monthly", "跑步")
        assert _parse_goal_title("add habit 早起") == ("habit", "早起")
        assert _parse_goal_title("add okr Q2上线") == ("okr", "Q2上线")
