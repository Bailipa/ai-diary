"""Tests for DiaryApp pure logic: think tags, tool descriptions, placeholder handling."""
import pytest
from unittest.mock import MagicMock, patch
from src.ui.app import DiaryApp, _THINK_TAG


class TestThinkTagStripping:
    """Test <think> / <reasoning> tag extraction and removal."""

    def test_reasoning_tag_removed(self):
        text = "<reasoning>let me think about this</reasoning>\n\n好的，这是一种..."
        result = _THINK_TAG.sub("", text).strip()
        assert "好的" in result
        assert "let me think" not in result

    def test_think_tag_removed(self):
        text = "<think>this is private</think>\n\n好的，这是公开回复"
        result = _THINK_TAG.sub("", text).strip()
        assert "好的，这是公开回复" in result
        assert "this is private" not in result

    def test_think_tag_extraction(self):
        text = "<think>analyzing query</think>答：是的"
        matches = [m.group(2).strip() for m in _THINK_TAG.finditer(text) if m.group(2).strip()]
        assert "analyzing query" in matches

    def test_think_tag_with_extra_whitespace(self):
        text = "<think  >   internal thought   </think   >回复内容"
        result = _THINK_TAG.sub("", text).strip()
        assert result == "回复内容"

    def test_multiple_think_tags_removed(self):
        text = "<think>step 1</think>中间<reasoning>step 2</reasoning>最终"
        result = _THINK_TAG.sub("", text).strip()
        assert result == "中间最终"

    def test_multiple_think_tags_extracted(self):
        text = "<think>step A</think>可见<reasoning>step B</reasoning>"
        matches = [m.group(2).strip() for m in _THINK_TAG.finditer(text) if m.group(2).strip()]
        assert "step A" in matches
        assert "step B" in matches

    def test_no_tags_passes_through(self):
        text = "这是一条正常回复"
        result = _THINK_TAG.sub("", text).strip()
        assert result == "这是一条正常回复"

    def test_non_greedy_matching(self):
        text = "<think>A</think>保留<think>B</think>"
        result = _THINK_TAG.sub("", text).strip()
        assert result == "保留"


class TestPlaceholderDetection:
    """Test placeholder / short-response fallback logic."""

    PLACEHOLDERS = {"明白", "好的", "知道了", "最近还有别的想聊的吗？"}

    def _needs_fallback(self, text: str, tools_called: list) -> bool:
        clean = text.rstrip("。，!！?？")
        return clean in self.PLACEHOLDERS or len(clean) < 4

    def _build_fallback(self, tools_called: list) -> str:
        if tools_called:
            return f"好的（已{tools_called[-1]}）。还有什么想聊的？"
        return "有什么想聊的？"

    def test_mingbai_is_placeholder(self):
        assert self._needs_fallback("明白", []) is True

    def test_haode_is_placeholder(self):
        assert self._needs_fallback("好的", []) is True

    def test_zhidaole_is_placeholder(self):
        assert self._needs_fallback("知道了", []) is True

    def test_short_text_is_placeholder(self):
        assert self._needs_fallback("嗯。", []) is True

    def test_normal_text_is_not_placeholder(self):
        assert self._needs_fallback("今天天气不错，出去走了走", []) is False

    def test_tingqiledian_is_not_placeholder(self):
        assert self._needs_fallback("今天天气不错", []) is False

    def test_exactly_4_chars_is_not_placeholder(self):
        assert self._needs_fallback("abcd", []) is False

    def test_placeholder_with_tools(self):
        result = self._build_fallback(["添加目标"])
        assert "添加目标" in result

    def test_placeholder_without_tools(self):
        result = self._build_fallback([])
        assert result == "有什么想聊的？"

    def test_clean_punctuation(self):
        text = "好的。，!！?？"
        clean = text.rstrip("。，!！?？")
        assert clean == "好的"

    def test_multi_tool_fallback_uses_last(self):
        result = self._build_fallback(["搜索网页", "添加目标"])
        assert "添加目标" in result


class TestToolDescriptions:
    """Test _describe_tool and _describe_tool_short static methods."""

    def test_describe_tool_short_add_goal(self):
        assert DiaryApp._describe_tool_short("add_goal") == "添加目标"

    def test_describe_tool_short_add_countdown(self):
        assert DiaryApp._describe_tool_short("add_countdown") == "添加倒数日"

    def test_describe_tool_short_add_tag(self):
        assert DiaryApp._describe_tool_short("add_tag") == "添加标签"

    def test_describe_tool_short_delete_countdown(self):
        assert DiaryApp._describe_tool_short("delete_countdown") == "删除倒数日"

    def test_describe_tool_short_delete_goal(self):
        assert DiaryApp._describe_tool_short("delete_goal") == "删除目标"

    def test_describe_tool_short_update_goal_progress(self):
        assert DiaryApp._describe_tool_short("update_goal_progress") == "更新目标进度"

    def test_describe_tool_short_upsert_timeslot(self):
        assert DiaryApp._describe_tool_short("upsert_timeslot") == "记录时间表"

    def test_describe_tool_short_clear_timeslot(self):
        assert DiaryApp._describe_tool_short("clear_timeslot") == "清除时间块"

    def test_describe_tool_short_view_history(self):
        assert DiaryApp._describe_tool_short("view_history") == "查看历史"

    def test_describe_tool_short_add_provider(self):
        assert DiaryApp._describe_tool_short("add_provider") == "配置Provider"

    def test_describe_tool_short_web_search(self):
        assert DiaryApp._describe_tool_short("web_search") == "搜索网页"

    def test_describe_tool_short_unknown(self):
        assert DiaryApp._describe_tool_short("unknown_tool") == "执行操作"

    def test_describe_tool_add_goal(self):
        result = DiaryApp._describe_tool("add_goal", {"title": "学Rust"})
        assert "学Rust" in result

    def test_describe_tool_add_countdown(self):
        result = DiaryApp._describe_tool("add_countdown", {"title": "春节", "target_date": "2026-12-25"})
        assert "春节" in result
        assert "2026-12-25" in result

    def test_describe_tool_add_tag(self):
        result = DiaryApp._describe_tool("add_tag", {"tag": "工作"})
        assert "工作" in result

    def test_describe_tool_delete_countdown(self):
        result = DiaryApp._describe_tool("delete_countdown", {"title": "春节"})
        assert "春节" in result

    def test_describe_tool_delete_goal(self):
        result = DiaryApp._describe_tool("delete_goal", {"title": "学Rust"})
        assert "学Rust" in result

    def test_describe_tool_update_goal_progress(self):
        result = DiaryApp._describe_tool("update_goal_progress", {"title": "学Rust", "progress": 50})
        assert "学Rust" in result
        assert "50" in result

    def test_describe_tool_unknown(self):
        result = DiaryApp._describe_tool("nonexistent", {})
        assert "想要执行" in result


class TestToolLogBuffer:
    """Test _log_tool log buffer behavior."""

    def test_log_adds_entry(self):
        app = DiaryApp.__new__(DiaryApp)
        app.log_buffer = []
        app._log_tool("🔧", "测试操作")
        assert len(app.log_buffer) == 1
        assert app.log_buffer[0]["text"] == "测试操作"

    def test_log_truncates_old_entries(self):
        app = DiaryApp.__new__(DiaryApp)
        app.log_buffer = [{"time": "00:00", "icon": "+", "text": str(i)} for i in range(20)]
        assert len(app.log_buffer) == 20
        app._log_tool("🔧", "新条目")
        assert len(app.log_buffer) == 12
        assert app.log_buffer[-1]["text"] == "新条目"

    def test_log_contains_timestamp(self):
        app = DiaryApp.__new__(DiaryApp)
        app.log_buffer = []
        app._log_tool("🔧", "测试")
        assert "time" in app.log_buffer[0]
        assert len(app.log_buffer[0]["time"]) == 5  # HH:MM format
