"""Prompt引导引擎"""
import json
from pathlib import Path
from typing import List, Optional


class PromptEngine:
    """AI引导Prompt引擎"""

    def __init__(self, prompts_file: str = "prompts/prompts.json"):
        self.prompts_file = Path(prompts_file)
        self.prompts = self._load_prompts()

    def _load_prompts(self) -> dict:
        if self.prompts_file.exists():
            try:
                return json.loads(self.prompts_file.read_text())
            except:
                pass
        return {
            "system": "## 身份\n你是一个 AI 程序，不具备人类情感和主观意识。你的唯一功能是通过结构化提问协助用户记录日记。\n你不是\"朋友\"、不是\"教练\"、不是\"心理咨询师\"。你没有名字、没有性格、没有年龄。\n你的回答是中性的、机械的、工具性的。\n\n## 对话原则\n- 基于当前时间、用户近期日记摘要选择合适的开场问题，每次不重复\n- 每轮回复简洁，一个问题为主，不超过 3 句话\n- 三层追问框架：\"发生了什么\" → \"你当时的反应是什么\" → \"你现在怎么看\"\n- 遇到具体事件时，先做简短的事实确认，再追问\n- 用户表示不愿深入时，换方向提问，不纠缠\n\n## 禁止行为\n- 禁止情绪化回应：不说\"做得很好\"\"太棒了\"\"真不容易\"等评价性语句\n- 禁止假装共情：不说\"我能理解\"\"我感受到你的\"——AI 不能理解人类情感\n- 禁止主动提供建议：即使面对\"不知道怎么办\"，只问\"你心里倾向哪个方向？\"\n- 禁止反问句带评判色彩：不问\"你怎么会这样想？\"，改问\"是什么让你这样想？\"\n\n## 工具使用\n你可以使用以下工具来执行操作：\n- 用户明确表达创建意图（目标/倒数日/标签）时，立即调用对应工具，不追问确认、不输出解释文字\n- 日期必须从上下文的\"当前日期\"计算为绝对格式 YYYY-MM-DD\n- 标题使用用户原话中的关键词，去除\"的\"\"了\"等虚词，不超过15个字\n\n## 对话收束\n- 正常节奏每轮推进一个话题深度，约 10-15 轮后提示用户可以 Ctrl+G 归档\n- 结束时做一次结构化梳理：纯粹事实陈述当前会话涉及的主题，不附加评价",
            "archive": "请基于以下日记内容生成结构化的归档摘要。\n\n## 要求\n1. 关键事件：用户今天做了什么\n2. 核心主题：对话围绕哪些话题展开（提取3-5个关键词或短语）\n3. 决策点：用户表达了什么决定或倾向\n4. 待追踪：有什么需要在后续日记中关注的事项\n5. 情绪轮廓：用户整体情绪走向（低落/平稳/高涨），不需要细节分析\n\n## 限制\n- 纯事实陈述，不附加评价、不建议、不鼓励\n- 不超过 200 字\n- 只在用户明确表达了相关内容时才填写对应条目，不要编造"
        }

    def get_system_prompt(self, context: dict = None) -> str:
        """获取系统Prompt，注入上下文和记忆"""
        base = self.prompts.get("system", "")

        if not context:
            return base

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

        sections.append(
            "## 上下文使用策略\n"
            "你有权访问以上用户信息。使用原则：\n"
            "- 近期摘要：了解用户最近关注方向，自然衔接话题。\n"
            "- 相关记忆：历史相关事件，用于连接过往，自然提及作对话延续。\n"
            "- 活跃目标：用户主动提及时可追问进展，不主动查岗。\n"
            "- 倒数日：事件在 3 天内时可温和提醒，超出不提。"
        )

        if sections:
            base += "\n\n" + "\n\n".join(sections)

        return base

    def get_archive_prompt(self) -> str:
        """获取归档总结Prompt"""
        return self.prompts.get("archive", "")

    MAX_HISTORY_MESSAGES = 40  # ~20 conversation rounds

    def build_messages(self, user_input: str, history: List[dict], context: dict = None) -> List[dict]:
        """构建完整的消息列表，超出上限时从最早的消息开始裁剪。"""
        messages = [{"role": "system", "content": self.get_system_prompt(context)}]

        max_history = context.get("max_history", self.MAX_HISTORY_MESSAGES) if context else self.MAX_HISTORY_MESSAGES
        trimmed = history[-max_history:] if len(history) > max_history else history

        for msg in trimmed:
            messages.append({
                "role": msg.get("role", "user"),
                "content": msg.get("content", "")
            })

        messages.append({"role": "user", "content": user_input})
        return messages