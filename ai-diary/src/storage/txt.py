"""TXT归档模块"""
import asyncio
from pathlib import Path
from datetime import datetime
from typing import Optional


class TxtArchiver:
    """TXT归档"""

    def __init__(self, diary_dir: str = "diary"):
        self.diary_dir = Path(diary_dir)
        self.diary_dir.mkdir(parents=True, exist_ok=True)

    async def export_session(self, session: dict) -> str:
        """导出会话到txt"""
        return await asyncio.to_thread(self._do_export, session)

    def _do_export(self, session: dict) -> str:
        date_str = datetime.fromisoformat(session["created_at"]).strftime("%Y-%m-%d")
        file_path = self.diary_dir / f"{date_str}.txt"
        content = self._format_session(session)
        if file_path.exists():
            existing = file_path.read_text()
            content = existing + "\n\n---\n\n" + content
        file_path.write_text(content)
        return str(file_path)

    def _format_session(self, session: dict) -> str:
        """格式化会话内容"""
        lines = [
            f"# 日记 - {datetime.fromisoformat(session['created_at']).strftime('%Y年%m月%d日 %H:%M')}",
            ""
        ]
        for msg in session.get("messages", []):
            role = "用户" if msg.get("role") == "user" else "AI"
            content = msg.get("content", "")
            lines.append(f"**{role}**: {content}")
            lines.append("")
        if session.get("summary"):
            lines.append("---")
            lines.append(f"**总结**: {session['summary']}")
            if session.get("summary_edited"):
                lines.append("(已手动编辑)")
        if session.get("tags"):
            lines.append(f"**标签**: {', '.join(session['tags'])}")
        return "\n".join(lines)

    async def read_diary(self, date: str) -> Optional[str]:
        """读取指定日期的日记"""
        return await asyncio.to_thread(self._do_read, date)

    def _do_read(self, date: str) -> Optional[str]:
        file_path = self.diary_dir / f"{date}.txt"
        return file_path.read_text() if file_path.exists() else None

    def list_diaries(self) -> list[str]:
        """列出所有日记文件"""
        return sorted([f.stem for f in self.diary_dir.glob("*.txt")])
