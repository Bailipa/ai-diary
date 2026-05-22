"""ContextService 测试 — 上下文构建引擎"""
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from src.services.context import ContextService


class TestContextService:
    async def test_build_basic(self):
        goal_mgr = MagicMock()
        goal_mgr.get_active_goals_for_ai = AsyncMock(return_value=[
            {"title": "学Rust", "type": "yearly", "progress": 30, "days_left": "还剩200天"}
        ])
        cd_mgr = MagicMock()
        cd_mgr.list_upcoming = AsyncMock(return_value=[
            {"title": "春节", "days_left": 15, "target_date": "2026-06-06"}
        ])
        storage = MagicMock()
        storage.get_recent_summaries = AsyncMock(return_value=[
            {"date": "2026-05-21T00:00:00", "summary": "今天学习了Python", "tags": ["学习"]}
        ])

        svc = ContextService(goal_mgr, cd_mgr, storage)
        result = await svc.build("今天学Rust")

        assert "today" in result
        assert len(result["active_goals"]) == 1
        assert len(result["upcoming_countdowns"]) == 1
        assert len(result["recent_summaries"]) == 1
        assert result["active_goals"][0]["title"] == "学Rust"

    async def test_build_empty(self):
        goal_mgr = MagicMock()
        goal_mgr.get_active_goals_for_ai = AsyncMock(return_value=[])
        cd_mgr = MagicMock()
        cd_mgr.list_upcoming = AsyncMock(return_value=[])
        storage = MagicMock()
        storage.get_recent_summaries = AsyncMock(return_value=[])

        svc = ContextService(goal_mgr, cd_mgr, storage)
        result = await svc.build()

        assert result["active_goals"] == []
        assert result["upcoming_countdowns"] == []
        assert result["recent_summaries"] == []

    async def test_goal_cap(self):
        """active_goals capped at 5"""
        goal_mgr = MagicMock()
        goal_mgr.get_active_goals_for_ai = AsyncMock(return_value=[
            {"title": f"goal_{i}", "type": "yearly", "progress": 0} for i in range(10)
        ])
        cd_mgr = MagicMock()
        cd_mgr.list_upcoming = AsyncMock(return_value=[])
        storage = MagicMock()
        storage.get_recent_summaries = AsyncMock(return_value=[])

        svc = ContextService(goal_mgr, cd_mgr, storage)
        result = await svc.build()
        assert len(result["active_goals"]) == 5

    async def test_countdown_cap(self):
        """upcoming_countdowns capped at 3"""
        goal_mgr = MagicMock()
        goal_mgr.get_active_goals_for_ai = AsyncMock(return_value=[])
        cd_mgr = MagicMock()
        cd_mgr.list_upcoming = AsyncMock(return_value=[
            {"title": f"cd_{i}", "days_left": i} for i in range(10)
        ])
        storage = MagicMock()
        storage.get_recent_summaries = AsyncMock(return_value=[])

        svc = ContextService(goal_mgr, cd_mgr, storage)
        result = await svc.build()
        assert len(result["upcoming_countdowns"]) == 3

    async def test_graceful_degradation(self):
        """When managers fail, context still builds without crashing."""
        goal_mgr = MagicMock()
        goal_mgr.get_active_goals_for_ai = AsyncMock(side_effect=Exception("db error"))
        cd_mgr = MagicMock()
        cd_mgr.list_upcoming = AsyncMock(side_effect=Exception("db error"))
        storage = MagicMock()
        storage.get_recent_summaries = AsyncMock(side_effect=Exception("db error"))

        svc = ContextService(goal_mgr, cd_mgr, storage)
        result = await svc.build()
        assert result["active_goals"] == []
        assert result["upcoming_countdowns"] == []
        assert result["recent_summaries"] == []

    async def test_with_memory(self):
        goal_mgr = MagicMock()
        goal_mgr.get_active_goals_for_ai = AsyncMock(return_value=[])
        cd_mgr = MagicMock()
        cd_mgr.list_upcoming = AsyncMock(return_value=[])
        storage = MagicMock()
        storage.get_recent_summaries = AsyncMock(return_value=[])
        memory_svc = MagicMock()
        memory_svc.recall = AsyncMock(return_value=[
            {"memory": "用户喜欢Rust编程", "id": "m1"}
        ])

        svc = ContextService(goal_mgr, cd_mgr, storage, memory_service=memory_svc)
        result = await svc.build("Rust")
        assert len(result["memories"]) == 1

    async def test_memory_failure_graceful(self):
        goal_mgr = MagicMock()
        goal_mgr.get_active_goals_for_ai = AsyncMock(return_value=[])
        cd_mgr = MagicMock()
        cd_mgr.list_upcoming = AsyncMock(return_value=[])
        storage = MagicMock()
        storage.get_recent_summaries = AsyncMock(return_value=[])
        memory_svc = MagicMock()
        memory_svc.recall = AsyncMock(side_effect=Exception("mem0 unavailable"))

        svc = ContextService(goal_mgr, cd_mgr, storage, memory_service=memory_svc)
        result = await svc.build("Rust")
        assert result["memories"] == []

    async def test_date_format(self):
        goal_mgr = MagicMock()
        goal_mgr.get_active_goals_for_ai = AsyncMock(return_value=[])
        cd_mgr = MagicMock()
        cd_mgr.list_upcoming = AsyncMock(return_value=[])
        storage = MagicMock()
        storage.get_recent_summaries = AsyncMock(return_value=[])

        svc = ContextService(goal_mgr, cd_mgr, storage)
        result = await svc.build()
        today = datetime.now()
        assert str(today.year) in result["today"]
        assert str(today.month).zfill(2) in result["today"] or str(today.month) in result["today"]
