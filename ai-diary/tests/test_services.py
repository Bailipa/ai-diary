import pytest
from src.services.session import SessionService as SessionManager
from src.services.goal import GoalService as GoalManager
from src.services.countdown import CountdownService as CountdownManager
from src.services.archive import ArchiveService as ArchiveManager


@pytest.mark.asyncio
async def test_create_and_get_session(storage):
    sm = SessionManager(storage)
    sid = await sm.create_session()
    assert sid is not None
    assert sm.current_session_id == sid

    session = await storage.get_session(sid)
    assert session is not None
    assert session["status"] == "active"
    assert session["messages"] == []


@pytest.mark.asyncio
async def test_add_message(storage):
    sm = SessionManager(storage)
    await sm.create_session()
    await sm.add_message("user", "今天天气不错")
    await sm.add_message("assistant", "是的，天气很好")

    msgs = await sm.get_messages()
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[0]["content"] == "今天天气不错"
    assert msgs[1]["role"] == "assistant"


@pytest.mark.asyncio
async def test_add_tag(storage):
    sm = SessionManager(storage)
    await sm.create_session()
    await sm.add_tag("工作")
    msgs = await sm.get_messages()
    session = await storage.get_session(sm.current_session_id)
    assert "工作" in session["tags"]


@pytest.mark.asyncio
async def test_create_goal(storage):
    gm = GoalManager(storage)
    gid = await gm.create_goal("学Rust", "yearly")
    assert gid is not None
    goals = await gm.list_goals(status="active")
    assert len(goals) >= 1
    titles = [g["title"] for g in goals]
    assert "学Rust" in titles


@pytest.mark.asyncio
async def test_active_goals_for_ai(storage):
    gm = GoalManager(storage)
    await gm.create_goal("跑步", "monthly")
    goals = await gm.get_active_goals_for_ai()
    assert len(goals) >= 1
    assert goals[0]["title"] == "跑步"


@pytest.mark.asyncio
async def test_countdown_crud(storage):
    cm = CountdownManager(storage)
    cid = await cm.add_countdown("春节", "2026-12-25")
    assert cid is not None
    cds = await cm.list_upcoming()
    assert any(c["title"] == "春节" for c in cds)


@pytest.mark.asyncio
async def test_abandon_empty_sessions(storage):
    sm = SessionManager(storage)
    await sm.create_session()
    active = await storage.get_active_session()
    assert active is not None
    await storage.abandon_empty_sessions()
    active2 = await storage.get_active_session()
    assert active2 is None or active2["status"] == "abandoned"


@pytest.mark.asyncio
async def test_writing_stats_empty(storage):
    stats = await storage.get_writing_stats()
    assert stats["month_count"] == 0
    assert stats["last_date"] is None


@pytest.mark.asyncio
async def test_add_provider_and_list(storage):
    provider = {
        "id": "p1",
        "name": "DeepSeek",
        "api_key": "sk-test",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "priority": 0,
        "is_active": True,
        "quota_remaining": None,
    }
    await storage.add_provider(provider)
    providers = await storage.get_active_providers()
    assert any(p["name"] == "DeepSeek" for p in providers)


@pytest.mark.asyncio
async def test_enable_provider(storage):
    provider = {
        "id": "p1",
        "name": "Test",
        "api_key": "sk-test",
        "base_url": "https://api.test.com/v1",
        "model": "test-model",
        "priority": 0,
        "is_active": True,
        "quota_remaining": None,
    }
    await storage.add_provider(provider)
    await storage.mark_provider_error("p1", "quota", "quota exceeded")
    providers = await storage.get_active_providers()
    assert not any(p["id"] == "p1" for p in providers)
    await storage.enable_provider_by_name("Test")
    providers = await storage.get_active_providers()
    assert any(p["name"] == "Test" for p in providers)
