"""会话管理器"""
from typing import Optional, List
from datetime import datetime


class SessionManager:
    """日记会话管理器"""

    def __init__(self, storage):
        self.storage = storage
        self.current_session_id: Optional[str] = None

    async def create_session(self) -> str:
        session_id = await self.storage.create_session()
        self.current_session_id = session_id
        return session_id

    async def get_current_session(self) -> Optional[dict]:
        if not self.current_session_id:
            return None
        return await self.storage.get_session(self.current_session_id)

    async def add_message(self, role: str, content: str):
        session = await self.get_current_session()
        if not session:
            return
        session["messages"].append({
            "role": role,
            "content": content,
            "timestamp": datetime.now().isoformat()
        })
        await self.storage.update_session(session)

    async def get_messages(self) -> List[dict]:
        session = await self.get_current_session()
        return session["messages"] if session else []

    async def set_summary(self, summary: str, edited: bool = False):
        session = await self.get_current_session()
        if not session:
            return
        session["summary"] = summary
        session["summary_edited"] = edited
        await self.storage.update_session(session)

    async def add_tag(self, tag: str):
        session = await self.get_current_session()
        if not session:
            return
        if tag not in session["tags"]:
            session["tags"].append(tag)
            await self.storage.update_session(session)

    async def remove_tag(self, tag: str):
        session = await self.get_current_session()
        if not session:
            return
        if tag in session["tags"]:
            session["tags"].remove(tag)
            await self.storage.update_session(session)

    async def archive(self):
        session = await self.get_current_session()
        if not session:
            return
        session["status"] = "archived"
        await self.storage.update_session(session)
        self.current_session_id = None
