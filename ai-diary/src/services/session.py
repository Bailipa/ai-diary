"""Session service — high-level session lifecycle (restore/create) without UI."""


class SessionService:
    """Session lifecycle service. Pure logic — no Textual dependency."""

    def __init__(self, session_manager, storage):
        self.session_manager = session_manager
        self.storage = storage

    async def get_or_create(self) -> dict:
        """Return session info dict for the TUI to render.

        Returns:
            {'action': 'restore', 'session_id': str, 'messages': list, 'msg_count': int}
            or
            {'action': 'create', 'session_id': str, 'messages': [], 'msg_count': 0}
        """
        await self.storage.abandon_empty_sessions()
        existing = await self.storage.get_active_session()
        if existing and existing.get("messages"):
            has_assistant = any(
                m.get("role") == "assistant" for m in existing["messages"]
            )
            if not has_assistant:
                await self.storage.abandon_session(existing["id"])
            else:
                self.session_manager.current_session_id = existing["id"]
                return {
                    "action": "restore",
                    "session_id": existing["id"],
                    "messages": existing["messages"],
                    "msg_count": len(existing["messages"]),
                }
        session_id = await self.session_manager.create_session()
        return {
            "action": "create",
            "session_id": session_id,
            "messages": [],
            "msg_count": 0,
        }
