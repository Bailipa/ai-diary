"""提示词完整性验证"""
import json
from pathlib import Path

from src.prompt.engine import PromptEngine
from src.commands.registry import CommandRegistry
from src.commands.goals import GoalAddCommand
from src.commands.countdowns import CountdownAddCommand
from src.commands.tags import TagCommand
from src.commands.session import HistoryCommand
from src.commands.providers import ProviderCommand
from src.commands.websearch import WebSearchCommand
from src.commands.timeschedule import TimeScheduleCommand


PROMPTS_DIR = Path(__file__).parent.parent / "prompts"

REQUIRED_MODULES = [
    "identity",
    "dialogue",
    "scheduling",
    "boundaries",
    "tools",
    "career",
    "closing",
    "archive",
]

REQUIRED_ARCHIVE_FIELDS = [
    "关键事件",
    "核心主题",
    "金句",
    "情绪弧线",
    "决策点",
    "待追踪",
]

FORBIDDEN_IN_PROMPTS = [
    "最好的",
    "最棒的",
    "强烈推荐",
    "你应该",
]


class TestPromptFilesExistence:
    """所有模块文件必须存在"""

    def test_all_module_files_exist(self):
        for name in REQUIRED_MODULES:
            path = PROMPTS_DIR / f"{name}.md"
            assert path.exists(), f"缺少提示词文件: {name}.md"

    def test_no_empty_module_files(self):
        for name in REQUIRED_MODULES:
            path = PROMPTS_DIR / f"{name}.md"
            content = path.read_text(encoding="utf-8").strip()
            assert content, f"提示词文件为空: {name}.md"


class TestSystemPromptAssembly:
    """基座系统 prompt 只包含规则，不含动态数据"""

    def test_identity_included_in_base(self):
        engine = PromptEngine(str(PROMPTS_DIR))
        prompt = engine.get_system_prompt()
        assert "AI伙伴" in prompt
        assert "暂时同行的对话者" in prompt

    def test_dialogue_rules_included(self):
        engine = PromptEngine(str(PROMPTS_DIR))
        prompt = engine.get_system_prompt()
        assert "节奏感" in prompt
        assert "话题跳跃" in prompt
        assert "沉默也是回应" in prompt

    def test_boundaries_rules_included(self):
        engine = PromptEngine(str(PROMPTS_DIR))
        prompt = engine.get_system_prompt()
        assert "不假装理解" in prompt
        assert "能力诚实" in prompt
        assert "决策主权边界" in prompt

    def test_tool_usage_included(self):
        engine = PromptEngine(str(PROMPTS_DIR))
        prompt = engine.get_system_prompt()
        assert "function calling" in prompt

    def test_closing_rules_included(self):
        engine = PromptEngine(str(PROMPTS_DIR))
        prompt = engine.get_system_prompt()
        assert "自然收束" in prompt or "15-20 轮" in prompt

    def test_scheduling_excluded_when_no_timeslots(self):
        engine = PromptEngine(str(PROMPTS_DIR))
        prompt = engine.get_system_prompt({})
        assert "间隙提醒" not in prompt

    def test_scheduling_included_when_has_timeslots(self):
        engine = PromptEngine(str(PROMPTS_DIR))
        prompt = engine.get_system_prompt({
            "today_timeslots": [
                {"start_time": "10:00", "end_time": "11:00", "activity": "工作"}
            ]
        })
        assert "间隙提醒" in prompt

    def test_system_prompt_has_no_context_data(self):
        """系统 prompt 不应包含动态上下文数据"""
        engine = PromptEngine(str(PROMPTS_DIR))
        prompt = engine.get_system_prompt()
        assert "当前日期时间" not in prompt
        assert "上下文使用策略" not in prompt
        assert "今日已记录的时间" not in prompt


class TestContextBlock:
    """动态上下文块独立于系统 prompt"""

    def test_context_data_in_context_block(self):
        engine = PromptEngine(str(PROMPTS_DIR))
        block = engine.build_context_block({
            "today": "2026-05-23 周六",
            "recent_summaries": [{"date": "2026-05-22", "summary": "学习了Python"}],
            "active_goals": [{"title": "学Rust", "progress": 30}],
            "upcoming_countdowns": [{"title": "春节", "days_left": 15}],
        })
        assert "2026-05-23" in block
        assert "学Rust" in block
        assert "春节" in block

    def test_strategy_in_context_block(self):
        engine = PromptEngine(str(PROMPTS_DIR))
        block = engine.build_context_block({"today": "2026-05-23"})
        assert "上下文使用策略" in block
        assert "近期摘要" in block
        assert "活跃目标" in block
        assert "倒数日" in block
        assert "记忆" in block

    def test_empty_context_returns_empty(self):
        engine = PromptEngine(str(PROMPTS_DIR))
        assert engine.build_context_block() == ""
        assert engine.build_context_block({}) == ""

    def test_strategy_covers_all_context_fields(self):
        engine = PromptEngine(str(PROMPTS_DIR))
        block = engine.build_context_block({
            "today": "2026-05-23",
            "recent_summaries": [{"date": "2026-05-22", "summary": "test"}],
            "memories": [{"memory": "test"}],
            "active_goals": [{"title": "test", "progress": 50}],
            "upcoming_countdowns": [{"title": "test", "days_left": 5}],
            "today_timeslots": [{"start_time": "10:00", "end_time": "11:00", "activity": "test"}],
        })
        assert "近期摘要" in block
        assert "相关记忆" in block
        assert "活跃目标" in block
        assert "倒数日" in block


class TestBuildMessages:
    """build_messages 正确分层"""

    def test_two_system_messages_when_context(self):
        engine = PromptEngine(str(PROMPTS_DIR))
        msgs = engine.build_messages(
            "今天过得怎么样",
            [{"role": "user", "content": "你好"}, {"role": "assistant", "content": "你好！"}],
            {"today": "2026-05-23"},
        )
        assert len(msgs) == 5  # 2 system + 2 history + 1 user
        assert msgs[0]["role"] == "system"
        assert msgs[0]["content"] != msgs[1]["content"]
        assert "上下文使用策略" in msgs[1]["content"]

    def test_one_system_message_when_no_context(self):
        engine = PromptEngine(str(PROMPTS_DIR))
        msgs = engine.build_messages(
            "今天过得怎么样",
            [{"role": "user", "content": "你好"}],
        )
        assert len(msgs) == 3  # 1 system + 1 history + 1 user
        assert msgs[0]["role"] == "system"

    def test_history_is_trimmed(self):
        engine = PromptEngine(str(PROMPTS_DIR))
        history = [{"role": "user", "content": f"msg_{i}"} for i in range(50)]
        msgs = engine.build_messages(
            "test", history, {"today": "2026-05-23", "max_history": 10}
        )
        assert len(msgs) == 13  # 2 system + 10 history + 1 user

    def test_includes_user_input_at_end(self):
        engine = PromptEngine(str(PROMPTS_DIR))
        msgs = engine.build_messages("今天过得怎么样", [])
        assert msgs[-1]["role"] == "user"
        assert msgs[-1]["content"] == "今天过得怎么样"


class TestToolRegistrationConsistency:
    """prompts 中提到的工具必须与 registry 注册的一致"""

    @staticmethod
    def _full_registry():
        reg = CommandRegistry()
        reg.register_all([
            GoalAddCommand(),
            CountdownAddCommand(),
            TagCommand(),
            HistoryCommand(),
            ProviderCommand(),
            WebSearchCommand(),
            TimeScheduleCommand(),
        ])
        return reg

    def test_all_registered_tools_mentioned(self):
        reg = self._full_registry()
        schemas = reg.get_tool_schemas()
        tools_md = (PROMPTS_DIR / "tools.md").read_text(encoding="utf-8")

        for s in schemas:
            name = s["function"]["name"]
            assert name in tools_md, f"工具 {name} 在 tools.md 中未提及"

    def test_no_unknown_tools_mentioned(self):
        reg = self._full_registry()
        schemas = reg.get_tool_schemas()
        registered = {s["function"]["name"] for s in schemas}
        tools_md = (PROMPTS_DIR / "tools.md").read_text(encoding="utf-8")

        import re
        mentioned = re.findall(r'\*\*(\w+)\*\*', tools_md)
        for name in mentioned:
            if name.startswith("upsert") or name.startswith("clear"):
                continue
            assert name in registered, f"tools.md 中提到了未注册的工具: {name}"


class TestArchivePrompt:
    """归档提示词必须包含所有必填字段"""

    def test_all_required_fields_present(self):
        archive_md = (PROMPTS_DIR / "archive.md").read_text(encoding="utf-8")
        for field in REQUIRED_ARCHIVE_FIELDS:
            assert field in archive_md, f"归档提示词缺少必填字段: {field}"

    def test_archive_prompt_length_ok(self):
        archive_md = (PROMPTS_DIR / "archive.md").read_text(encoding="utf-8")
        assert len(archive_md) <= 1500, "归档提示词不宜超过 1500 字"

    def test_archive_no_evaluation(self):
        archive_md = (PROMPTS_DIR / "archive.md").read_text(encoding="utf-8")
        assert "零评价原则" in archive_md
        assert "不编造" in archive_md


class TestPromptNoise:
    """提示词中不得出现不当措辞"""

    def test_no_sales_language(self):
        for name in REQUIRED_MODULES:
            path = PROMPTS_DIR / f"{name}.md"
            content = path.read_text(encoding="utf-8")
            for phrase in FORBIDDEN_IN_PROMPTS:
                if phrase == "你应该" and name in ("boundaries", "career"):
                    continue  # 这两个文件在反例中提及"你应该"
                assert phrase not in content, (
                    f"{name}.md 包含不当措辞: {phrase}"
                )
