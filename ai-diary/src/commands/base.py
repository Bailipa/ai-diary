import json
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class CommandResult:
    """命令执行结果，由TUI层转换为Widget渲染。

    messages: 要挂载的消息列表 [{"text": str, "classes": str}]
    effects:  触发副作用列表 ["update_sidebar", "archive", "new_session", etc.]
    error:    错误信息（非空时表示执行失败）
    data:     附加数据（如/history的日期参数等）
    """

    messages: list = field(default_factory=list)
    effects: list = field(default_factory=list)
    error: Optional[str] = None
    data: dict = field(default_factory=dict)

    @classmethod
    def ok(cls, text: str = None, classes: str = "help-msg",
           effects: list = None, data: dict = None):
        result = cls()
        if text:
            result.messages.append({"text": text, "classes": classes})
        if effects:
            result.effects.extend(effects)
        if data:
            result.data.update(data)
        return result

    @classmethod
    def fail(cls, error: str, text: str = None):
        result = cls(error=error)
        if text:
            result.messages.append({"text": text, "classes": "error-msg"})
        return result

    @classmethod
    def multi(cls, messages: list, effects: list = None, data: dict = None):
        """多条消息的便捷构造"""
        result = cls(messages=list(messages))
        if effects:
            result.effects.extend(effects)
        if data:
            result.data.update(data)
        return result


class Command:
    """命令基类。

    每个命令处理一个 /command。
    - execute(): 用户输入路径（文本参数）
    - execute_tool(): AI工具调用路径（JSON参数）
    - tool_schema: 单个工具定义（向后兼容）；子类可设置 _extra_tool_schemas 暴露多个
    - requires_confirmation: 是否需要用户确认
    """

    name: str
    brief: str
    tool_schema: dict | None = None
    requires_confirmation: bool = False

    def get_tool_schemas(self) -> list[dict]:
        """获取所有AI可调用工具定义。含 tool_schema + _extra_tool_schemas。"""
        schemas = []
        if self.tool_schema:
            schemas.append(self.tool_schema)
        extra = getattr(self, '_extra_tool_schemas', None)
        if extra:
            schemas.extend(extra)
        return schemas

    async def execute(self, args: str, ctx: "CommandContext") -> CommandResult:
        """执行用户输入的命令。args 为命令名之后的所有内容。"""
        raise NotImplementedError

    async def execute_tool(self, arguments: dict, ctx: "CommandContext") -> dict:
        """从AI工具调用执行。arguments为已解析的JSON对象。
        返回dict: 成功时 {"ok": True, ...}；失败时 {"ok": False, "error": str}
        """
        raise NotImplementedError


@dataclass
class CommandContext:
    """命令执行上下文，提供所有依赖注入。"""

    storage: Any
    session_manager: Any
    llm_pool: Any
    prompt_engine: Any
    goal_manager: Any
    countdown_manager: Any
    tag_manager: Any
    archive_manager: Any
    provider_service: Any
    registry: "CommandRegistry"
    doctor_service: Any = None
    memory_service: Any = None
    time_schedule_manager: Any = None
    web_search_service: Any = None
