"""Archive service — wraps ArchiveManager for TUI consumption."""


class ArchiveService:
    """Archive service. Pure logic — no Textual dependency."""

    def __init__(self, archive_manager):
        self.archive_manager = archive_manager

    async def archive(self, session_id: str) -> dict:
        """Archive a session and return result dict.

        Returns:
            {'summary': str, 'file_path': str}
        """
        return await self.archive_manager.archive_session(session_id)
