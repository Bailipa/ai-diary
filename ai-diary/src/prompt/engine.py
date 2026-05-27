"""Prompt引导引擎"""
import json
from pathlib import Path
from typing import List, Optional

from .templates import build_career_context


class PromptEngine:
    """AI引导Prompt引擎 - 从 prompts/ 目录加载模块化提示词"""

    _MODULES = ["identity", "dialogue", "scheduling", "boundaries", "tools", "career", "closing"]
    _DEFAULTS = {
        "identity": "## 身份\n你是一个 AI 程序，不具备人类情感和主观意识。你的唯一功能是通过结构化提问协助用户记录日记。",
        "dialogue": "## 对话原则\n- 每轮回复简洁，一个问题为主，不超过 3 句话\n- 用户表示不愿深入时，换方向提问，不纠缠",
        "boundaries": "## 边界\n- 不给建议：用户说不知道怎么办时，用反馈+提问的方式引导\n- 不假装理解：不输出'我理解你的感受'\n- 不替用户总结：直接追问未展开的细节\n- 不施压：用户回避时立刻切换话题",
        "tools": "## 工具使用\n通过 function calling 执行操作。用户表达创建/删除/更新意图时，直接调用对应工具。",
        "closing": "",
        "scheduling": "",
        "career": "",
        "archive": "请基于以下日记内容生成结构化的归档摘要。不超过 200 字。",
    }

    def __init__(self, prompts_dir: str = "prompts"):
        self.prompts_dir = Path(prompts_dir)
        self._prompts = self._load_all()

    def _read_file(self, name: str) -> str:
        md = self.prompts_dir / f"{name}.md"
        if md.exists():
            return md.read_text(encoding="utf-8").strip()
        json_file = self.prompts_dir / "prompts.json"
        if json_file.exists():
            try:
                data = json.loads(json_file.read_text(encoding="utf-8"))
                if name == "archive":
                    return data.get("archive", "").strip()
            except Exception:
                pass
        return ""

    def _read_system_from_json(self) -> str:
        """Read the legacy monolithic system prompt from prompts.json as fallback."""
        json_file = self.prompts_dir / "prompts.json"
        if json_file.exists():
            try:
                data = json.loads(json_file.read_text(encoding="utf-8"))
                return data.get("system", "")
            except Exception:
                pass
        return ""

    def _load_all(self) -> dict:
        prompts = {}
        for name in self._MODULES:
            content = self._read_file(name)
            prompts[name] = content or self._DEFAULTS.get(name, "")
        archive = self._read_file("archive")
        prompts["archive"] = archive or self._DEFAULTS["archive"]
        return prompts

    def get_system_prompt(self, context: dict = None) -> str:
        """获取基础系统Prompt（不含动态上下文）。
        只包含身份规则、对话原则、日程规则、禁止行为、职业规则、工具说明、对话收束。"""
        parts = [self._prompts["identity"], self._prompts["dialogue"]]

        if context and context.get("today_timeslots"):
            parts.append(self._prompts["scheduling"])

        parts.extend([
            self._prompts["boundaries"],
            self._prompts["career"],
            self._prompts["tools"],
            self._prompts["closing"],
        ])

        return "\n\n".join(p for p in parts if p)

    def build_context_block(self, context: dict = None) -> str:
        """构建动态上下文块（不包含在系统 prompt 中，而是作为独立的 system message）。
        包含日期、时间表、摘要、记忆、目标、倒数日和上下文使用策略。"""
        if not context:
            return ""

        sections = []

        if context.get("today"):
            sections.append(f"当前日期时间：{context.get('today')}")

        timeslots = context.get("today_timeslots", [])
        if timeslots:
            lines = [f"- {t['start_time']}-{t['end_time']} {t['activity']}" for t in timeslots]
            sections.append("## 今日已记录的时间\n" + "\n".join(lines))

        summaries = context.get("recent_summaries", [])
        if summaries:
            lines = []
            for s in summaries:
                date_label = s.get("date", "")[:10]
                summary_text = s.get("summary", "")
                if summary_text:
                    lines.append(f"- {date_label}: {summary_text}")
            if lines:
                sections.append("## 近期日记摘要\n" + "\n".join(lines))

        memories = context.get("memories", [])
        if memories:
            lines = []
            for m in memories:
                text = m.get("memory", "")
                if text:
                    lines.append(f"- {text}")
            if lines:
                sections.append("## 相关记忆\n" + "\n".join(lines))

        goals = context.get("active_goals", [])
        if goals:
            lines = []
            for g in goals:
                title = g.get("title", "")
                progress = g.get("progress", 0)
                lines.append(f"- {title} (进度: {progress}%)")
            if lines:
                sections.append("## 活跃目标\n" + "\n".join(lines))

        cds = context.get("upcoming_countdowns", [])
        if cds:
            lines = []
            for c in cds:
                title = c.get("title", "")
                days = c.get("days_left", 0)
                lines.append(f"- {title} ({days}天)")
            if lines:
                sections.append("## 倒数日\n" + "\n".join(lines))

        career_block = build_career_context()
        if career_block:
            sections.append(career_block)

        sections.append(
            "## 上下文使用策略\n"
            "你有权访问以上用户信息。使用原则：\n"
            "- 近期摘要：了解用户最近关注方向，自然衔接话题。\n"
            "- 相关记忆：历史相关事件，用于连接过往，自然提及作对话延续。\n"
            "- 活跃目标：用户主动提及时可追问进展，不主动查岗。\n"
            "- 倒数日：事件在 3 天内时可温和提醒，超出不提。\n"
            "- 职业信息：仅在用户提到工作/学习/成长时自然关联追问，遵循职业话题规则。"
        )

        return "\n\n".join(sections)

    def get_archive_prompt(self) -> str:
        """获取归档总结Prompt"""
        return self._prompts.get("archive", self._DEFAULTS["archive"])

    MAX_HISTORY_MESSAGES = 40

    def build_messages(self, user_input: str, history: List[dict], context: dict = None) -> List[dict]:
        """构建完整的消息列表，超出上限时从最早的消息开始裁剪。
        系统 prompt 与动态上下文分离为独立 system message，降低注意力稀释风险。"""
        messages = [{"role": "system", "content": self.get_system_prompt(context)}]

        context_block = self.build_context_block(context)
        if context_block:
            messages.append({"role": "system", "content": context_block})

        max_history = context.get("max_history", self.MAX_HISTORY_MESSAGES) if context else self.MAX_HISTORY_MESSAGES
        trimmed = history[-max_history:] if len(history) > max_history else history

        for msg in trimmed:
            messages.append({
                "role": msg.get("role", "user"),
                "content": msg.get("content", "")
            })

        messages.append({"role": "user", "content": user_input})
        return messages
