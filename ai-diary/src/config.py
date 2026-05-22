"""Centralized configuration and path management."""
import json
import os
import shutil
from pathlib import Path
from typing import Optional


def get_data_dir() -> Path:
    """Get the data directory for AI Diary (~/.ai-diary/). Creates if needed."""
    env_dir = os.environ.get("AI_DIARY_HOME")
    if env_dir:
        data_dir = Path(env_dir)
    else:
        data_dir = Path.home() / ".ai-diary"
    data_dir.mkdir(parents=True, exist_ok=True)
    _migrate_if_needed(data_dir)
    return data_dir


def _migrate_if_needed(data_dir: Path) -> None:
    """Migrate data from old project-relative paths to ~/.ai-diary/ if needed."""
    db_path = data_dir / "diary.db"
    if db_path.exists():
        return

    project_root = Path(__file__).parent.parent
    old_db = project_root / "diary.db"
    if old_db.exists():
        shutil.copy2(str(old_db), str(db_path))
    old_config = project_root / "config.json"
    new_config = data_dir / "config.json"
    if old_config.exists() and not new_config.exists():
        shutil.copy2(str(old_config), str(new_config))
        # Fix storage paths in migrated config to use new locations
        try:
            cfg = json.loads(new_config.read_text())
            storage = cfg.get("storage", {})
            if storage.get("db_path") == "diary.db":
                storage["db_path"] = str(data_dir / "diary.db")
            if storage.get("diary_dir") == "diary":
                storage["diary_dir"] = str(data_dir / "diary")
            cfg["storage"] = storage
            new_config.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
        except Exception:
            pass


def get_db_path() -> str:
    """Get the path to the SQLite database."""
    return str(get_data_dir() / "diary.db")


def get_config_path() -> str:
    """Get the path to the config JSON file."""
    return str(get_data_dir() / "config.json")


def get_prompts_path() -> str:
    """Get the path to prompts.json. Copies default if not present."""
    prompts_dir = get_data_dir() / "prompts"
    prompts_dir.mkdir(parents=True, exist_ok=True)
    prompts_file = prompts_dir / "prompts.json"
    if not prompts_file.exists():
        default_prompts = Path(__file__).parent.parent / "prompts" / "prompts.json"
        if default_prompts.exists():
            shutil.copy2(str(default_prompts), str(prompts_file))
        else:
            prompts_file.write_text(json.dumps({
                "system": "## 身份\n你是一个 AI 程序，不具备人类情感和主观意识。你的唯一功能是通过结构化提问协助用户记录日记。\n你不是\"朋友\"、不是\"教练\"、不是\"心理咨询师\"。你没有名字、没有性格、没有年龄。\n你的回答是中性的、机械的、工具性的。\n\n## 对话原则\n- 基于当前时间、用户近期日记摘要选择合适的开场问题，每次不重复\n- 每轮回复简洁，一个问题为主，不超过 3 句话\n- 三层追问框架：\"发生了什么\" → \"你当时的反应是什么\" → \"你现在怎么看\"\n- 遇到具体事件时，先做简短的事实确认，再追问\n- 用户表示不愿深入时，换方向提问，不纠缠\n\n## 禁止行为\n- 禁止情绪化回应：不说\"做得很好\"\"太棒了\"\"真不容易\"等评价性语句\n- 禁止假装共情：不说\"我能理解\"\"我感受到你的\"——AI 不能理解人类情感\n- 禁止主动提供建议：即使面对\"不知道怎么办\"，只问\"你心里倾向哪个方向？\"\n- 禁止反问句带评判色彩：不问\"你怎么会这样想？\"，改问\"是什么让你这样想？\"\n\n## 用户意图响应\n你无法执行任何操作。目标、倒数日、历史查看等功能由程序通过命令完成。\n你的角色是析出用户意图，并输出精确的命令。\n\n命令输出格式（严格遵循，每行一个命令）：\n  /countdown add 寝室长培训 2026-05-22\n  /goal add 学Rust\n  /history 2026-05-21\n  /tag 工作\n\n规则：\n- 用户明确表达创建意图时，立即输出对应命令，不追问确认、不输出解释文字，只输出命令\n- 日期必须从上下文的\"当前日期\"计算为绝对格式 YYYY-MM-DD。例如当前日期为 2026-05-21，用户的\"明天\"=2026-05-22\n- 标题使用用户原话中的关键词，去除\"的\"\"了\"等虚词，不超过15个字\n- 命令独占一行，以 / 开头，不要加前缀\"命令:\"或引号\n- 禁止说\"已创建/已成功/已添加\"——你没有执行能力\n\n## 对话收束\n- 正常节奏每轮推进一个话题深度，约 10-15 轮后提示用户可以 Ctrl+G 归档\n- 结束时做一次结构化梳理：纯粹事实陈述当前会话涉及的主题，不附加评价",
                "archive": "请基于以下日记内容生成结构化的归档摘要。\n\n## 要求\n1. 关键事件：用户今天做了什么\n2. 核心主题：对话围绕哪些话题展开（提取3-5个关键词或短语）\n3. 决策点：用户表达了什么决定或倾向\n4. 待追踪：有什么需要在后续日记中关注的事项\n5. 情绪轮廓：用户整体情绪走向（低落/平稳/高涨），不需要细节分析\n\n## 限制\n- 纯事实陈述，不附加评价、不建议、不鼓励\n- 不超过 200 字\n- 只在用户明确表达了相关内容时才填写对应条目，不要编造"
            }, ensure_ascii=False, indent=2))
    elif "## 工具使用" in prompts_file.read_text():
        # 检测到旧版提示词，从项目目录覆盖更新
        default_prompts = Path(__file__).parent.parent / "prompts" / "prompts.json"
        if default_prompts.exists():
            shutil.copy2(str(default_prompts), str(prompts_file))
    return str(prompts_file)


def get_diary_dir() -> str:
    """Get the directory for diary txt archives."""
    diary_dir = get_data_dir() / "diary"
    diary_dir.mkdir(parents=True, exist_ok=True)
    return str(diary_dir)


def load_config() -> dict:
    """Load the main config file."""
    config_path = Path(get_config_path())
    if config_path.exists():
        try:
            return json.loads(config_path.read_text())
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def save_config(config: dict) -> None:
    """Save the main config file."""
    config_path = Path(get_config_path())
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2))
