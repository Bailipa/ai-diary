"""Context service — builds the context dict injected into LLM prompts.

Integrates goals, countdowns, recent summaries with actual content,
and semantic memory recall via mem0.
"""
from datetime import datetime


class ContextService:
    """Gathers goals, countdowns, summaries, and memories for PromptEngine."""

    def __init__(self, goal_manager, countdown_manager, storage, memory_service=None):
        self.goal_manager = goal_manager
        self.countdown_manager = countdown_manager
        self.storage = storage
        self.memory_service = memory_service

    async def build(self, user_input: str = "") -> dict:
        active_goals = []
        upcoming = []
        recent_summaries = []
        memories = []
        timeslots = []

        try:
            active_goals = await self.goal_manager.get_active_goals_for_ai()
        except Exception:
            pass
        try:
            upcoming = await self.countdown_manager.list_upcoming()
        except Exception:
            pass
        try:
            recent_summaries = await self.storage.get_recent_summaries(limit=3)
        except Exception:
            pass
        if self.memory_service and user_input:
            try:
                memories = await self.memory_service.recall(user_input, top_k=3)
            except Exception:
                pass
        try:
            today = datetime.now().strftime("%Y-%m-%d")
            timeslots = await self.storage.get_today_timeslots(today)
        except Exception:
            pass

        return {
            "today": datetime.now().strftime("%Y-%m-%d %H:%M %A"),
            "recent_summaries": recent_summaries,
            "memories": memories,
            "active_goals": active_goals[:5],
            "upcoming_countdowns": upcoming[:3],
            "today_timeslots": timeslots,
        }
