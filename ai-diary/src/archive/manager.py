"""归档管理器"""
import logging
from typing import Optional

logger = logging.getLogger("ai_diary.archive")


class ArchiveManager:
    """归档管理器 - 支持手动编辑"""

    def __init__(self, llm_pool, storage, txt_archiver, prompt_engine=None):
        self.llm_pool = llm_pool
        self.storage = storage
        self.txt_archiver = txt_archiver
        self.prompt_engine = prompt_engine

    async def archive_session(self, session_id: str, allow_edit: bool = True) -> dict:
        """归档会话"""
        session = await self.storage.get_session(session_id)
        if not session:
            raise ValueError("Session not found")

        logger.info("Archiving session %s (%d messages)", session_id, len(session["messages"]))
        summary = await self._generate_summary(session["messages"])
        session["summary"] = summary
        session["summary_edited"] = False
        session["status"] = "archived"
        await self.storage.update_session(session)
        file_path = await self.txt_archiver.export_session(session)

        logger.info("Archive complete: %s", file_path)
        return {"summary": session["summary"], "file_path": file_path}

    async def _generate_summary(self, messages: list[dict]) -> str:
        """调用LLM生成总结，使用 prompts.json 中的归档提示词"""
        all_messages = "\n".join([
            f"{'用户' if m['role'] == 'user' else 'AI'}: {m['content']}"
            for m in messages if m.get("content")
        ])

        if self.prompt_engine:
            archive_prompt = self.prompt_engine.get_archive_prompt()
        else:
            archive_prompt = "请为这段日记生成一个简洁的总结，包括：1）今天的主要事件；2）用户的情绪变化；3）重要的收获或感悟。不超过100字。"

        prompt = f"{archive_prompt}\n\n日记内容：\n{all_messages}"

        response = await self.llm_pool.chat([
            {"role": "user", "content": prompt}
        ])
        return response