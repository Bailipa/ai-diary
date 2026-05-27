"""Diary TUI应用"""
import asyncio
import logging
import re
from pathlib import Path
from datetime import datetime
from time import monotonic as _clock
from collections import deque

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Static, Header, Footer, Markdown
from textual.binding import Binding

from .widgets import HistoryInput

from ..config import get_db_path, get_diary_dir, get_prompts_path, load_config, get_data_dir, get_config_path
from ..services.provider import ProviderService
from ..services.archive import ArchiveService
from ..services.context import ContextService
from ..services.doctor import DoctorService
from ..services.memory import MemoryService
from ..services.search import WebSearchService
from ..services.goal import GoalService
from ..services.countdown import CountdownService
from ..services.tag import TagService

from ..llm.pool import ConfirmationRequired
from ..commands import CommandRegistry, CommandContext
from ..commands.help import HelpCommand
from ..commands.session import HistoryCommand, ArchiveCommand
from ..commands.goals import GoalAddCommand, GoalsListCommand
from ..commands.countdowns import CountdownAddCommand, CountdownsListCommand
from ..commands.providers import ProviderCommand
from ..commands.summaries import SummariesCommand, SummaryCommand
from ..commands.tags import TagCommand
from ..commands.doctor import DoctorCommand
from ..commands.edit import EditCommand
from ..commands.memory import MemoryCommand
from ..commands.search import SearchCommand
from ..commands.timeschedule import TimeScheduleCommand
from ..commands.websearch import WebSearchCommand

logger = logging.getLogger("ai_diary")

_STREAM_RENDER_INTERVAL = 0.04
_TYPING_ANIM_INTERVAL = 0.4
_THINK_TAG = re.compile(r"<(think|reasoning)\s*>(.*?)</\1\s*>", re.DOTALL)


class DiaryApp(App):
    """AI日记TUI应用"""

    CSS_PATH = Path(__file__).parent / "diary.tcss"

    BINDINGS = [
        Binding("ctrl_q", "quit", "退出"),
        Binding("ctrl_g", "archive", "归档"),
        Binding("ctrl_c", "cancel_or_quit", "取消/退出"),
        Binding("end", "scroll_bottom_key", "回到底部", show=False),
    ]

    _default_theme = "monokai"

    def __init__(self):
        super().__init__()
        self.storage = None
        self.session_manager = None
        self.llm_pool = None
        self.prompt_engine = None
        self.goal_manager = None
        self.countdown_manager = None
        self.tag_manager = None
        self.archive_service = None
        self.config = {}
        self._refresh_task = None
        self._awaiting_provider = False
        self._archiving = False
        self.archive_service = None
        self.context_service = None
        self.doctor_service = None
        self.memory_service = None
        self.registry = None
        self.command_context = None
        self._pending_confirm = None
        self._pending_confirm_msg = None
        self.web_search_service = None
        self.log_buffer = []
        self._last_user_message = None
        self._chat_task: asyncio.Task | None = None
        self._archive_task: asyncio.Task | None = None
        self._cancelling: bool = False
        self._streaming: bool = False
        self._scroll_pending: bool = False
        self._input_history: deque = deque(maxlen=100)

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            with Vertical(id="sidebar"):
                yield Static("", id="today-date")
                yield Static("", id="stats-display")
                yield Static("\u2500" * 28, id="sidebar-sep")
                yield Static("倒数日", classes="section-title")
                yield Static("暂无倒数日", id="countdowns-list", classes="sidebar-empty")
                yield Static("目标", classes="section-title")
                yield Static("暂无目标", id="goals-list", classes="sidebar-empty")
                yield Static("\U0001f550 时间表", classes="section-title")
                yield Static("暂无时间记录", id="timeslot-display", classes="sidebar-empty")
            with Vertical(id="main"):
                with Vertical(id="chat"):
                    yield Static("欢迎使用AI日记！正在启动...", id="welcome", classes="loading-msg")
            with Vertical(id="sidebar-right"):
                yield Static("\U0001f527 工具日志", classes="section-title")
                yield Static("", id="tool-log", classes="sidebar-empty")
        yield Footer()

    # ── loading helpers ──

    def _loading_msg(self, text: str) -> None:
        try:
            self.query_one("#welcome").update(text)
        except Exception:
            pass

    def _clear_loading(self) -> None:
        try:
            self.query_one("#welcome").remove()
        except Exception:
            pass

    # ── input lifecycle ──

    async def _show_input(self) -> None:
        try:
            old = self.query_one("#user-input")
            old.focus()
            return
        except Exception:
            pass
        input_widget = HistoryInput(
            placeholder="输入内容...",
            id="user-input",
            history=self._input_history,
        )
        await self.query_one("#chat").mount(input_widget)
        input_widget.focus()
        self.scroll_bottom()

    def _hide_input(self) -> None:
        try:
            self.query_one("#user-input").remove()
        except Exception:
            pass

    # ── mount ──

    async def on_mount(self):
        self._loading_msg("正在初始化服务...")
        await self._init_services()
        self._loading_msg("正在加载记忆系统...")
        await self.memory_service.init()
        self._clear_loading()
        self._refresh_task = asyncio.create_task(self._periodic_refresh())
        providers = await self.llm_pool.get_active_providers()
        if not providers:
            await self._show_no_provider_help()

    async def _init_services(self):
        log_dir = get_data_dir()
        log_file = log_dir / "diary.log"
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            handlers=[
                logging.FileHandler(str(log_file), encoding="utf-8"),
            ],
        )

        from ..storage.sqlite import SQLiteStorage
        from ..storage.txt import TxtArchiver
        from ..services.session import SessionService as SessionManager
        from ..llm.pool import LlmPool
        from ..prompt.engine import PromptEngine
        from ..services.goal import GoalService as GoalManager
        from ..services.countdown import CountdownService as CountdownManager
        from ..services.tag import TagService as TagManager
        from ..services.archive import ArchiveService
        from ..time_schedule import TimeScheduleManager

        self.config = load_config()

        db_path = self.config.get("storage", {}).get("db_path", get_db_path())
        diary_dir = self.config.get("storage", {}).get("diary_dir", get_diary_dir())

        theme_name = self.config.get("ui", {}).get("theme", "monokai")
        self.theme = theme_name

        self.storage = SQLiteStorage(db_path)
        await self.storage.init_db()

        txt_archiver = TxtArchiver(diary_dir)

        self.session_manager = SessionManager(self.storage)
        self.llm_pool = LlmPool(self.storage)
        prompts_spec = self.config.get("prompts", {}).get("dir", "prompts")
        self.prompt_engine = PromptEngine(prompts_dir=prompts_spec)
        self.goal_manager = GoalManager(self.storage)
        self.countdown_manager = CountdownManager(self.storage)
        self.tag_manager = TagManager(self.storage)
        self.archive_service = ArchiveService(self.llm_pool, self.storage, txt_archiver, self.prompt_engine)
        self.time_schedule_manager = TimeScheduleManager(self.storage)

        self.provider_service = ProviderService(self.storage, self.llm_pool)

        self.archive_service = ArchiveService(self.llm_pool, self.storage, txt_archiver, self.prompt_engine)
        self.memory_service = MemoryService(self.llm_pool, str(get_data_dir()))
        self.web_search_service = WebSearchService(
            self.config.get("search", {}).get("tavily_api_key", "")
        )
        self.context_service = ContextService(
            self.goal_manager, self.countdown_manager, self.storage,
            memory_service=self.memory_service,
        )
        self.doctor_service = DoctorService(
            self.storage, self.llm_pool,
            config_path=get_config_path(),
            diary_dir=diary_dir,
            prompts_path=get_prompts_path(),
        )

        self.registry = CommandRegistry()
        self.registry.register_all([
            HelpCommand(),
            HistoryCommand(),
            ArchiveCommand(),
            GoalAddCommand(),
            GoalsListCommand(),
            CountdownAddCommand(),
            CountdownsListCommand(),
            ProviderCommand(),
            SummariesCommand(),
            SummaryCommand(),
            TagCommand(),
            DoctorCommand(),
            EditCommand(),
            MemoryCommand(),
            SearchCommand(),
            TimeScheduleCommand(),
            WebSearchCommand(),
        ])

        self.command_context = CommandContext(
            storage=self.storage,
            session_manager=self.session_manager,
            llm_pool=self.llm_pool,
            prompt_engine=self.prompt_engine,
            goal_manager=self.goal_manager,
            countdown_manager=self.countdown_manager,
            tag_manager=self.tag_manager,
            archive_manager=self.archive_service,
            provider_service=self.provider_service,
            doctor_service=self.doctor_service,
            memory_service=self.memory_service,
            registry=self.registry,
            time_schedule_manager=self.time_schedule_manager,
            web_search_service=self.web_search_service,
        )

        await self._init_session()
        await self._update_sidebar()
        logger.info("Services initialized")

    async def _show_no_provider_help(self):
        chat = self.query_one("#chat")
        await chat.mount(Static(
            "\n\u26a0\ufe0f 尚未配置LLM Provider，需要先配置才能使用AI功能。\n\n"
            "输入 /provider add 开始配置，或输入 /help 查看所有命令。\n",
            classes="message help-msg"
        ))
        await self._show_input()

    async def _init_session(self):
        info = await self.session_manager.get_or_create()
        chat = self.query_one("#chat")

        if info["action"] == "restore":
            session = await self.session_manager.get_current_session()
            if session:
                session_date = datetime.fromisoformat(session["created_at"]).date()
                today = datetime.now().date()
                if session_date != today:
                    try:
                        await self.archive_service.archive(info["session_id"])
                        self.notify(f"已自动归档 {session_date} 的日记")
                        logger.info("Auto-archived session from %s", session_date)
                    except Exception as e:
                        logger.warning("Auto-archive failed for session %s: %s", info.get("session_id"), e)
                    info = await self.session_manager.get_or_create()

        if info["action"] == "restore":
            widgets = []
            widgets.append(Static(
                f"继续上次的对话（{info['msg_count']} 条消息）。输入 /help 查看命令。",
                classes="message help-msg"
            ))
            for msg in info["messages"]:
                content = msg.get("content", "")
                if not content:
                    continue
                if msg.get("role") == "user":
                    widgets.append(Static(f"你: {content}", classes="message user-msg"))
                else:
                    widgets.append(Markdown(f"AI:\n\n{content}", classes="message ai-msg"))
            if widgets:
                await chat.mount_all(widgets)
        else:
            chat.remove_children()
            await chat.mount(Static(
                "你好！今天过得怎么样？有什么想分享的吗？", classes="message ai-msg"
            ))

        await self._show_input()

    async def _update_sidebar(self):
        today = datetime.now().strftime("%Y年%m月%d日 %A")
        weekdays = {"Monday": "周一", "Tuesday": "周二", "Wednesday": "周三",
                     "Thursday": "周四", "Friday": "周五", "Saturday": "周六", "Sunday": "周日"}
        for en, cn in weekdays.items():
            today = today.replace(en, cn)
        self.query_one("#today-date").update(today)

        try:
            stats = await self.storage.get_writing_stats()
            month_count = stats.get("month_count", 0)
            last_date = stats.get("last_date")
            if month_count > 0:
                parts = [f"本月 {month_count} 篇"]
                if last_date:
                    parts.append(f"最近 {last_date}")
                self.query_one("#stats-display").update(" | ".join(parts))
            else:
                self.query_one("#stats-display").update("")
        except Exception:
            self.query_one("#stats-display").update("")

        try:
            cds = await self.countdown_manager.list_upcoming()
        except Exception:
            cds = []
        cd_widget = self.query_one("#countdowns-list")
        if cds:
            cd_widget.set_class(False, "sidebar-empty")
            cd_widget.update("\n".join(
                [f"\u25aa {c['title']} ({c['days_left']}天)" for c in cds]
            ))
        else:
            cd_widget.set_class(True, "sidebar-empty")
            cd_widget.update("暂无倒数日")

        try:
            goals = await self.goal_manager.list_goals(status="active")
        except Exception:
            goals = []
        goal_widget = self.query_one("#goals-list")
        if goals:
            goal_widget.set_class(False, "sidebar-empty")
            goal_widget.update("\n".join(
                [f"\u25aa {g['title']} ({g['progress']}%)" for g in goals[:5]]
            ))
        else:
            goal_widget.set_class(True, "sidebar-empty")
            goal_widget.update("暂无目标")

        try:
            slots = await self.time_schedule_manager.list_today()
        except Exception:
            slots = []
        ts_widget = self.query_one("#timeslot-display")
        if slots:
            ts_widget.set_class(False, "sidebar-empty")
            ts_widget.update(self.time_schedule_manager.format_sidebar(slots))
        else:
            ts_widget.set_class(True, "sidebar-empty")
            ts_widget.update("暂无时间记录")

    async def _periodic_refresh(self):
        while True:
            await asyncio.sleep(30)
            try:
                await self._update_sidebar()
            except Exception:
                pass

    async def on_input_submitted(self, event):
        if event.input.id == "user-input":
            text = event.input.value.strip()
            if text:
                event.input.commit(text)
            await self._handle_user_input(text)

    async def _handle_user_input(self, user_input: str):
        self._hide_input()

        if not user_input:
            await self._show_input()
            return

        if self._awaiting_provider:
            await self._parse_provider_input(user_input)
            self._awaiting_provider = False
            await self._show_input()
            return

        if self._pending_confirm is not None:
            await self._handle_confirmation(user_input)
            await self._show_input()
            return

        if user_input in ("重试", "retry") and self._last_user_message:
            user_input = self._last_user_message

        if user_input.startswith("/"):
            await self._handle_command(user_input)
            await self._show_input()
            return

        self._last_user_message = user_input

        chat = self.query_one("#chat")

        providers = await self.llm_pool.get_active_providers()
        if not providers:
            await chat.mount(Static(
                "\n\U0001f4dd 欢迎！首先需要配置一个 AI Provider。\n\n"
                "支持 OpenAI / DeepSeek / 火山方舟 / Ollama 等。\n\n"
                "请直接输入 Provider 配置信息，格式:\n"
                "  name=名称 url=API地址 key=密钥 model=模型名\n\n"
                "示例（OpenAI）:\n"
                "  name=OpenAI url=https://api.openai.com/v1 key=sk-xxx model=gpt-4o-mini\n\n"
                "示例（DeepSeek）:\n"
                "  name=DeepSeek url=https://api.deepseek.com/v1 key=sk-xxx model=deepseek-chat\n\n"
                "示例（Ollama本地）:\n"
                "  name=Ollama url=http://localhost:11434/v1 key=ollama model=qwen2.5\n",
                classes="message help-msg"
            ))
            self._awaiting_provider = True
            self.scroll_bottom()
            await self._show_input()
            return

        ts = datetime.now().strftime("%H:%M")
        user_msg = Static(f"[{ts}] 你: {user_input}", classes="message user-msg")
        await chat.mount(user_msg)
        await self.session_manager.add_message("user", user_input)

        ts = datetime.now().strftime("%H:%M")
        prefix = f"[{ts}] AI: "
        thinking_msg = Markdown(prefix, classes="message ai-msg streaming")
        await chat.mount(thinking_msg)
        self.scroll_bottom()

        self._streaming = True
        self._cancelling = False
        accumulated = []

        async def _run():
            return await self._chat_with_tools(user_input, thinking_msg, accumulated, prefix)

        self._chat_task = asyncio.create_task(_run())

        try:
            final_response = await self._chat_task
        except asyncio.CancelledError:
            partial = "".join(accumulated).strip() if accumulated else ""
            if partial:
                thinking_msg.update(f"{prefix}\n\n{partial}\n\n*[已取消]*")
            else:
                thinking_msg.update(f"{prefix}*[已取消]*")
            self._streaming = False
            self.scroll_bottom()
            await self._show_input()
            return
        except ConfirmationRequired as cr:
            label = self._describe_tool(cr.tool_name, cr.arguments)
            self._pending_confirm = (cr.tool_name, cr.arguments)
            confirm_msg = await chat.mount(Static(
                f"\u2139\ufe0f {label}\n确认执行？输入 y 确认，n 取消。",
                classes="message help-msg"
            ))
            self._pending_confirm_msg = confirm_msg
            thinking_msg.set_class(False, "streaming")
            self._streaming = False
            self.scroll_bottom()
            await self._show_input()
            return
        except Exception as e:
            logger.warning("LLM chat failed: %s", e)
            err_text = str(e)
            if "所有Provider均失败" in err_text:
                err_text = (
                    "所有Provider均调用失败，请检查Provider配置和网络连接。"
                    "输入 /provider list 查看状态。"
                )
            thinking_msg.update(f"{prefix}\u274c 生成失败 - {err_text[:120]}")
            thinking_msg.set_class(False, "streaming")
            self._streaming = False
            self.scroll_bottom()
            await self._show_input()
            return

        self._streaming = False

        if final_response:
            thinking_msg.update(f"{prefix}\n\n{final_response}")
            thinking_msg.set_class(False, "streaming")
            await self.session_manager.add_message("assistant", final_response)

            if not self._cancelling:
                await self.memory_service.remember([
                    {"role": "user", "content": user_input},
                    {"role": "assistant", "content": final_response},
                ])

        self.scroll_bottom()
        await self._show_input()

    async def _chat_with_tools(self, user_input: str, thinking_msg=None, accumulated=None, prefix: str = "AI: ") -> str:
        if accumulated is None:
            accumulated = []

        history = await self.session_manager.get_messages()
        context = await self.context_service.build(user_input)
        messages = self.prompt_engine.build_messages(user_input, history[:-1], context)
        tools = self.registry.get_tool_schemas()

        _NO_CONFIRM_TOOLS = {
            "add_tag", "view_history", "delete_countdown", "delete_goal",
            "update_goal_progress", "upsert_timeslot", "clear_timeslot",
            "add_provider", "web_search",
        }

        async def tool_handler(tool_name: str, arguments: dict) -> dict:
            cmd = self.registry._find_by_tool_name(tool_name)
            if cmd and cmd.requires_confirmation and tool_name not in _NO_CONFIRM_TOOLS:
                raise ConfirmationRequired(tool_name, arguments)
            result = await self.registry.execute_tool(tool_name, arguments, self.command_context)
            await self._update_sidebar()
            info = self._describe_tool_short(tool_name)
            if result.get("ok") and tool_name == "web_search":
                self._log_tool("\U0001f50d", f"搜索完成 \u2192 {result.get('count', '?')}条")
            return result

        tools_called = []
        thought_parts = []
        last_render = 0.0
        typing_active = True
        dots = 0
        _typing_timer = None

        if thinking_msg:
            def _animate_typing():
                nonlocal dots, typing_active
                if not typing_active:
                    return
                try:
                    dot_str = "." * ((dots % 4))
                    thinking_msg.update(f"{prefix}{dot_str}")
                except Exception:
                    pass
                dots += 1

            _typing_timer = self.set_interval(_TYPING_ANIM_INTERVAL, _animate_typing)

        try:
            async for event in self.llm_pool.stream_chat_with_tool_loop(
                messages, tools, tool_handler
            ):
                if self._cancelling:
                    break

                if event["type"] == "text":
                    if typing_active:
                        typing_active = False
                    accumulated.append(event["content"])
                    now = _clock()
                    if now - last_render >= _STREAM_RENDER_INTERVAL:
                        if thinking_msg:
                            thinking_msg.update(f"{prefix}{''.join(accumulated)}")
                        self.scroll_bottom()
                        last_render = now

                elif event["type"] == "thinking":
                    thought_parts.append(event["content"])

                elif event["type"] == "tool":
                    info = self._describe_tool_short(event["name"])
                    tools_called.append(info)
                    desc = f"调用 {info}"
                    if event["name"] == "web_search":
                        desc = f"搜索 \"{event.get('args', {}).get('query', '')}\""
                    elif event["name"] == "upsert_timeslot":
                        desc = f"记录 {event.get('args', {}).get('activity', '')}"
                    self._log_tool("\U0001f527", desc)
                    if thinking_msg:
                        thinking_msg.update(f"{prefix}正在{info}...")
        except ConfirmationRequired:
            raise
        finally:
            if _typing_timer is not None:
                _typing_timer.stop()

        if self._cancelling:
            return ""

        if thought_parts:
            self._log_tool("\U0001f4ad", f"思考: {''.join(thought_parts)}")

        full_text = "".join(accumulated).strip()
        for m in _THINK_TAG.finditer(full_text):
            extracted = m.group(2).strip()
            if extracted:
                self._log_tool("\U0001f4ad", f"思考: {extracted}")
        result = _THINK_TAG.sub("", full_text).strip()
        _PLACEHOLDERS = {"明白", "好的", "知道了", "最近还有别的想聊的吗？"}
        clean = result.rstrip("。，!！?？")
        if clean in _PLACEHOLDERS or len(clean) < 4:
            if tools_called:
                result = f"好的（已{tools_called[-1]}）。还有什么想聊的？"
            else:
                result = "有什么想聊的？"
        return result

    @staticmethod
    def _describe_tool_short(tool_name: str) -> str:
        return {
            "add_goal": "添加目标",
            "add_countdown": "添加倒数日",
            "add_tag": "添加标签",
            "delete_countdown": "删除倒数日",
            "delete_goal": "删除目标",
            "update_goal_progress": "更新目标进度",
            "upsert_timeslot": "记录时间表",
            "clear_timeslot": "清除时间块",
            "view_history": "查看历史",
            "add_provider": "配置Provider",
            "web_search": "搜索网页",
        }.get(tool_name, "执行操作")

    def _log_tool(self, icon: str, text: str):
        now = datetime.now().strftime("%H:%M")
        self.log_buffer.append({"time": now, "icon": icon, "text": text})
        if len(self.log_buffer) > 12:
            self.log_buffer = self.log_buffer[-12:]
        try:
            widget = self.query_one("#tool-log")
            if widget:
                lines = [
                    f"{entry['time']} {entry['icon']} {entry['text']}"
                    for entry in self.log_buffer
                ]
                widget.set_class(False, "sidebar-empty")
                widget.update("\n".join(lines))
        except Exception:
            pass

    async def _handle_confirmation(self, user_input: str):
        chat = self.query_one("#chat")
        tool_name, arguments = self._pending_confirm

        if user_input.lower() in ("y", "yes", "是"):
            ts = datetime.now().strftime("%H:%M")
            await chat.mount(Static(
                f"[{ts}] 你: {user_input}", classes="message user-msg"
            ))
            thinking_msg = Markdown(f"AI:\u23f3 执行中...", classes="message ai-msg")
            await chat.mount(thinking_msg)

            result = await self.registry.execute_tool(tool_name, arguments, self.command_context)
            await self._update_sidebar()

            if result.get("ok"):
                thinking_msg.update(f"AI: \u2705 已完成 - {self._describe_tool(tool_name, arguments)}")
            else:
                thinking_msg.update(
                    f"AI: \u274c 执行失败 - {result.get('error', '未知错误')}"
                )
        else:
            ts = datetime.now().strftime("%H:%M")
            await chat.mount(Static(
                f"[{ts}] 你: {user_input}", classes="message user-msg"
            ))
            await chat.mount(Static(
                f"系统: 已取消 {tool_name}", classes="message help-msg"
            ))

        self._pending_confirm = None
        if self._pending_confirm_msg:
            self._pending_confirm_msg.remove()
            self._pending_confirm_msg = None
        self.scroll_bottom()

    @staticmethod
    def _describe_tool(tool_name: str, arguments: dict) -> str:
        descriptions = {
            "add_goal": f"想要添加目标 '{arguments.get('title', '')}'",
            "add_countdown": f"想要添加倒数日 '{arguments.get('title', '')}'（{arguments.get('target_date', '')}）",
            "add_tag": f"想要添加标签 '{arguments.get('tag', '')}'",
            "delete_countdown": f"想要删除倒数日 '{arguments.get('title', '')}'",
            "delete_goal": f"想要删除目标 '{arguments.get('title', '')}'",
            "update_goal_progress": f"想要更新目标 '{arguments.get('title', '')}' 进度至 {arguments.get('progress', '')}%",
        }
        return descriptions.get(tool_name, f"想要执行 {tool_name}")

    async def _handle_command(self, cmd_line: str):
        result = await self.registry.execute(cmd_line, self.command_context)
        await self._apply_command_result(result)

    async def _apply_command_result(self, result):
        chat = self.query_one("#chat")
        for msg in result.messages:
            await chat.mount(Static(msg["text"], classes=f"message {msg['classes']}"))

        for effect in result.effects:
            if effect == "update_sidebar":
                await self._update_sidebar()
            elif effect == "archive":
                self.action_archive()
            elif effect == "await_provider_input":
                self._awaiting_provider = True
            elif effect == "rebuild_chat":
                await self._rebuild_chat()

        self.scroll_bottom()

    async def _parse_provider_input(self, text: str):
        chat = self.query_one("#chat")

        if text.startswith("/"):
            await chat.mount(Static("系统: 已取消添加Provider。", classes="message help-msg"))
            self._awaiting_provider = False
            return

        provider = await self.provider_service.parse_input(text)
        if provider is None:
            await chat.mount(Static(
                "系统: \u274c 信息不完整。需要提供 name, url, key, model。\n"
                "格式: name=名称 url=API地址 key=密钥 model=模型名\n"
                "或用 | 分隔: 名称 | API地址 | 密钥 | 模型名",
                classes="message error-msg"
            ))
            return

        result = await self.provider_service.add_provider(provider)
        if result["ok"]:
            await chat.mount(Static(
                f"系统: \u2705 已添加Provider '{provider['name']}' (model: {provider['model']})。\n"
                "现在可以开始对话了！输入 /provider test 测试连接。",
                classes="message help-msg"
            ))
        else:
            await chat.mount(Static(
                f"系统: \u274c 添加失败 - {result['error']}", classes="message error-msg"
            ))

    def action_archive(self):
        if self._archiving:
            return
        session_id = self.session_manager.current_session_id
        if session_id:
            self._archiving = True
            self._archive_task = asyncio.create_task(self._do_archive(session_id))

    async def _do_archive(self, session_id: str):
        try:
            result = await self.archive_service.archive(session_id)
            self.notify(f"已归档: {result['file_path']}")
            logger.info("Session archived: %s \u2192 %s", session_id, result['file_path'])
            await self.memory_service.remember(
                [{"role": "user", "content": f"日记摘要: {result['summary']}"}],
                metadata={"type": "archive_summary"},
            )
            await self.session_manager.get_or_create()
            chat = self.query_one("#chat")
            chat.remove_children()
            await chat.mount(Static(
                "你好！今天过得怎么样？有什么想分享的吗？", classes="message ai-msg"
            ))
            await self._update_sidebar()
            await self._show_input()
        except Exception as e:
            logger.warning("Archive failed for session %s: %s", session_id, e)
            self.notify(f"归档失败: {e}", severity="error")
        finally:
            self._archiving = False

    def scroll_bottom(self):
        if not self._scroll_pending:
            self._scroll_pending = True
            self.set_timer(0.05, self._do_scroll_bottom)

    def _do_scroll_bottom(self):
        self._scroll_pending = False
        try:
            chat = self.query_one("#chat")
            if chat.max_scroll_y > 0:
                chat.scroll_to(y=chat.max_scroll_y, animate=False)
        except Exception:
            pass

    def action_scroll_bottom_key(self):
        self._scroll_pending = False
        try:
            chat = self.query_one("#chat")
            chat.scroll_to(y=chat.max_scroll_y, animate=False)
        except Exception:
            pass

    def action_cancel_or_quit(self):
        if self._streaming:
            self._cancelling = True
            if self._chat_task and not self._chat_task.done():
                self._chat_task.cancel()
            if self._archive_task and not self._archive_task.done():
                self._archive_task.cancel()
            self.notify("已取消 AI 生成")
        else:
            self.exit()

    async def _rebuild_chat(self):
        session = await self.session_manager.get_current_session()
        chat = self.query_one("#chat")
        self._hide_input()
        chat.remove_children()
        if session and session.get("messages"):
            widgets = []
            for msg in session["messages"]:
                content = msg.get("content", "")
                if not content:
                    continue
                if msg.get("role") == "user":
                    widgets.append(Static(f"你: {content}", classes="message user-msg"))
                else:
                    widgets.append(Markdown(f"AI:\n\n{content}", classes="message ai-msg"))
            if widgets:
                await chat.mount_all(widgets)
        else:
            await chat.mount(Static(
                "你好！今天过得怎么样？有什么想分享的吗？", classes="message ai-msg"
            ))
        self.scroll_bottom()
        await self._show_input()


def run_diary():
    app = DiaryApp()
    app.run()
