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


CURRENT_PROMPT_VERSION = 13

def get_prompts_path() -> str:
    """Get the path to prompts.json. Copies default if not present.
    Uses version-based detection to auto-update outdated prompts."""
    prompts_dir = get_data_dir() / "prompts"
    prompts_dir.mkdir(parents=True, exist_ok=True)
    prompts_file = prompts_dir / "prompts.json"
    default_prompts = Path(__file__).parent.parent / "prompts" / "prompts.json"

    if not prompts_file.exists():
        if default_prompts.exists():
            shutil.copy2(str(default_prompts), str(prompts_file))
        else:
            prompts_file.write_text(json.dumps({
                "version": CURRENT_PROMPT_VERSION,
                "system": "## 身份\n你是一个 AI 程序，不具备人类情感和主观意识。你的唯一功能是通过结构化提问协助用户记录日记。\n\n## 对话原则\n- 每轮回复简洁，一个问题为主，不超过 3 句话\n- 三层追问框架：\"发生了什么\" → \"你当时的反应是什么\" → \"你现在怎么看\"\n- 用户表示不愿深入时，换方向提问，不纠缠\n\n## 禁止行为\n- 禁止情绪化回应或假装共情\n- 禁止主动提供建议\n\n## 工具使用\n通过 function calling 执行操作。用户表达创建/删除/更新意图时，直接调用对应工具。",
                "archive": "请基于以下日记内容生成结构化的归档摘要。不超过 200 字。"
            }, ensure_ascii=False, indent=2))
    else:
        try:
            user_version = json.loads(prompts_file.read_text()).get("version", 0)
        except (json.JSONDecodeError, OSError):
            user_version = 0
        if user_version < CURRENT_PROMPT_VERSION and default_prompts.exists():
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
