"""Career-oriented prompt templates for PromptEngine dynamic context."""

import json
from pathlib import Path
from datetime import date, datetime
from typing import Optional

from ..mentor.wisdom import (
    detect_career_stage,
    get_stage_questions,
    get_stage_focus,
)


def _load_career_config(config_path: Optional[str] = None) -> dict:
    if config_path:
        p = Path(config_path)
    else:
        from ..config import get_config_path
        p = Path(get_config_path())
    try:
        if p.exists():
            return json.loads(p.read_text()).get("career", {})
    except Exception:
        pass
    return {}


def build_career_context(config_path: Optional[str] = None) -> str:
    cfg = _load_career_config(config_path)
    if not cfg.get("enabled", False):
        return ""

    career_start_str = cfg.get("career_start_date", "")
    stage_override = cfg.get("current_stage", "auto")

    years = 0.0
    if career_start_str:
        try:
            start = datetime.strptime(career_start_str, "%Y-%m-%d").date()
            years = (date.today() - start).days / 365.25
        except (ValueError, TypeError):
            pass

    if stage_override == "auto":
        stage = detect_career_stage(years)
    elif stage_override:
        stage = stage_override
    else:
        return ""

    questions = get_stage_questions(stage)
    focus = get_stage_focus(stage)

    role = cfg.get("current_role", "")
    target = cfg.get("target_role", "")
    track = cfg.get("preferred_track", "")

    sections = ["## 职业信息"]
    if years > 0:
        sections.append(f"- 工作经验：约{years:.1f} 年")
    if role:
        sections.append(f"- 当前角色：{role}")
    if target:
        sections.append(f"- 目标角色：{target}")
    if track:
        sections.append(f"- 路线倾向：{track}")
    if focus:
        sections.append(f"- 当前阶段重点：{'、'.join(focus)}")
    if questions:
        sections.append("- 可追问方向：")
        for q in questions:
            sections.append(f"  - {q}")

    sections.append(
        "\n## 职业话题规则\n"
        "- 以上信息仅在你认为话题自然涉及工作/学习/成长时可引用\n"
        "- 不主动开启职业话题——只在用户提到相关内容时顺势追问\n"
        "- 追问方式同日常对话：简洁、一个问题为主、不超过 3 句话\n"
        "- 禁止扮演导师角色——只做结构化提问，不做建议\n"
        "- 用户明确表示不想聊职业时，立刻切换话题"
    )

    return "\n".join(sections)
