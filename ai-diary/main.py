#!/usr/bin/env python3
"""AI Diary - 本地AI日记软件入口"""
import sys
import os
from pathlib import Path

# Ensure the data directory is set up relative to home, not CWD
os.environ.setdefault("AI_DIARY_HOME", str(Path.home() / ".ai-diary"))

# Add package to path if running from source
_pkg_dir = Path(__file__).parent
if str(_pkg_dir) not in sys.path:
    sys.path.insert(0, str(_pkg_dir))


def main():
    from src.ui.app import DiaryApp
    app = DiaryApp()
    app.run()


if __name__ == "__main__":
    main()
