"""LlmPool 测试 — 故障转移、工具调用循环"""
import json
import pytest
import httpx
from unittest.mock import AsyncMock, MagicMock, patch

from src.llm.pool import LlmPool, ConfirmationRequired


def _provider_dict(overrides=None):
    base = {
        "id": "p1",
        "name": "test-provider",
        "api_key": "sk-test",
        "base_url": "https://api.test.com/v1",
        "model": "test-model",
        "priority": 0,
        "is_active": True,
        "quota_remaining": None,
    }
    if overrides:
        base.update(overrides)
    return base


def _mock_storage():
    s = MagicMock()
    s.mark_provider_error = AsyncMock()
    s.mark_provider_success = AsyncMock()
    return s


class TestLlmPoolChat:
    async def test_chat_success(self):
        storage = _mock_storage()
        storage.get_active_providers = AsyncMock(return_value=[_provider_dict()])
        pool = LlmPool(storage)

        mock_response = {"choices": [{"message": {"content": "你好！"}}]}
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = mock_response

        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(return_value=mock_resp)
            result = await pool.chat([{"role": "user", "content": "hi"}])
            assert result == "你好！"

    async def test_chat_failover(self):
        storage = _mock_storage()
        p1 = _provider_dict({"id": "p1", "name": "bad"})
        p2 = _provider_dict({"id": "p2", "name": "good", "priority": 1})
        storage.get_active_providers = AsyncMock(return_value=[p1, p2])
        pool = LlmPool(storage)

        good_response = {"choices": [{"message": {"content": "hello"}}]}

        async def post_side_effect(url, **kwargs):
            if "bad" in str(url):
                raise httpx.ConnectError("connection refused")
            mock = MagicMock()
            mock.status_code = 200
            mock.json.return_value = good_response
            return mock

        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(side_effect=post_side_effect)
            result = await pool.chat([{"role": "user", "content": "hi"}])
            assert result == "hello"

    async def test_quota_exhausted_skipped(self):
        storage = _mock_storage()
        p1 = _provider_dict({"id": "p1", "name": "quota-exhausted", "quota_remaining": 0})
        p2 = _provider_dict({"id": "p2", "name": "ok", "priority": 1})
        storage.get_active_providers = AsyncMock(return_value=[p1, p2])
        pool = LlmPool(storage)

        good_response = {"choices": [{"message": {"content": "ok"}}]}
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = good_response

        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(return_value=mock_resp)
            result = await pool.chat([{"role": "user", "content": "hi"}])
            assert result == "ok"


class TestChatWithToolLoop:
    async def test_no_tool_calls_returns_content(self):
        storage = _mock_storage()
        storage.get_active_providers = AsyncMock(return_value=[_provider_dict()])
        pool = LlmPool(storage)

        response = {"choices": [{"message": {"content": "好的，我来问关于这个目标的问题"}}]}
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = response

        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(return_value=mock_resp)
            result = await pool.chat_with_tool_loop(
                [{"role": "user", "content": "我想学Rust"}],
                [{"type": "function", "function": {"name": "add_goal", "description": "", "parameters": {}}}],
                AsyncMock(),
            )
            assert "好的" in result

    async def test_single_tool_call(self):
        storage = _mock_storage()
        storage.get_active_providers = AsyncMock(return_value=[_provider_dict()])
        pool = LlmPool(storage)

        tool_call_response = {
            "choices": [{"message": {
                "content": None,
                "tool_calls": [{
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "add_goal", "arguments": '{"title":"学Rust","goal_type":"yearly"}'}
                }]
            }}]
        }
        final_response = {"choices": [{"message": {"content": "✅ 已添加年度目标 '学Rust'"}}]}

        call_count = [0]
        async def post_side_effect(url, **kwargs):
            mock = MagicMock()
            mock.status_code = 200
            call_count[0] += 1
            mock.json.return_value = tool_call_response if call_count[0] == 1 else final_response
            return mock

        tool_handler_called = []
        async def tool_handler(name, args):
            tool_handler_called.append((name, args))
            return {"ok": True, "title": "学Rust", "goal_type": "yearly"}

        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(side_effect=post_side_effect)
            result = await pool.chat_with_tool_loop(
                [{"role": "user", "content": "我想学Rust"}],
                [{"type": "function", "function": {"name": "add_goal", "description": "", "parameters": {}}}],
                tool_handler,
            )
            assert "已添加" in result
            assert len(tool_handler_called) == 1
            assert tool_handler_called[0][0] == "add_goal"


class TestConfirmationRequired:
    def test_exception_creation(self):
        cr = ConfirmationRequired("add_goal", {"title": "test", "goal_type": "yearly"})
        assert cr.tool_name == "add_goal"
        assert cr.arguments == {"title": "test", "goal_type": "yearly"}
