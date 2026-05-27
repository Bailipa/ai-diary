import pytest_asyncio
import tempfile
import os
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

os.environ.setdefault("AI_DIARY_HOME", str(Path.home() / ".ai-diary"))

from src.storage.sqlite import SQLiteStorage
from src.commands import CommandContext, CommandRegistry
from src.commands.goals import GoalAddCommand, GoalsListCommand
from src.commands.countdowns import CountdownAddCommand, CountdownsListCommand
from src.commands.tags import TagCommand
from src.commands.session import HistoryCommand
from src.services.session import SessionService as SessionManager
from src.services.goal import GoalService as GoalManager
from src.services.countdown import CountdownService as CountdownManager


@pytest_asyncio.fixture
async def storage():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    storage = SQLiteStorage(db_path)
    await storage.init_db()
    yield storage
    os.unlink(db_path)


@pytest_asyncio.fixture
async def full_registry():
    """Registry with all AI-callable commands registered."""
    reg = CommandRegistry()
    reg.register_all([
        GoalAddCommand(),
        GoalsListCommand(),
        CountdownAddCommand(),
        CountdownsListCommand(),
        TagCommand(),
        HistoryCommand(),
    ])
    return reg


def mock_llm_pool():
    """Return a MagicMock for LlmPool."""
    pool = MagicMock()
    pool.chat = AsyncMock(return_value="这是一个测试回复")
    pool.chat_with_tool_loop = AsyncMock(return_value="工具执行后的回复")
    pool.stream_chat = MagicMock()
    pool.get_active_providers = AsyncMock(return_value=[
        {"id": "p1", "name": "test", "api_key": "sk-test",
         "base_url": "https://api.test.com/v1", "model": "test-model",
         "priority": 0, "is_active": True, "quota_remaining": None}
    ])
    return pool


def make_command_context(storage=None, session_mgr=None, llm_pool=None,
                         prompt_engine=None, goal_mgr=None, cd_mgr=None,
                         tag_mgr=None, archive_mgr=None, provider_svc=None,
                         registry=None, doctor_svc=None, memory_svc=None):
    """Factory for CommandContext with sensible defaults."""
    return CommandContext(
        storage=storage or MagicMock(),
        session_manager=session_mgr or MagicMock(),
        llm_pool=llm_pool or mock_llm_pool(),
        prompt_engine=prompt_engine or MagicMock(),
        goal_manager=goal_mgr or MagicMock(),
        countdown_manager=cd_mgr or MagicMock(),
        tag_manager=tag_mgr or MagicMock(),
        archive_manager=archive_mgr or MagicMock(),
        provider_service=provider_svc or MagicMock(),
        registry=registry or MagicMock(),
        doctor_service=doctor_svc or MagicMock(),
        memory_service=memory_svc or MagicMock(),
    )
