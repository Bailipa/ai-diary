"""Countdown service — countdown CRUD and reminder checking."""
from typing import List, Optional
from datetime import date, datetime, timedelta


class CountdownService:
    """倒数日服务"""

    def __init__(self, storage):
        self.storage = storage

    async def add_countdown(self, title: str, target_date: str,
                            reminder_days: List[int] = None, auto_created: bool = False,
                            source_session: str = None) -> str:
        cd = {
            "title": title,
            "target_date": target_date,
            "reminder_days": reminder_days or [7, 3, 1],
            "auto_created": auto_created,
            "source_session": source_session
        }
        return await self.storage.add_countdown(cd)

    async def list_upcoming(self) -> List[dict]:
        countdowns = await self.storage.get_upcoming_countdowns()
        result = []
        today = date.today()
        for cd in countdowns:
            target = datetime.fromisoformat(cd["target_date"]).date()
            days_left = (target - today).days
            if days_left >= 0:
                result.append({
                    "id": cd["id"],
                    "title": cd["title"],
                    "target_date": cd["target_date"],
                    "days_left": days_left,
                    "reminder_days": cd["reminder_days"]
                })
        return result

    async def delete_countdown(self, title: str) -> bool:
        return await self.storage.delete_countdown_by_title(title)

    async def check_reminders(self) -> List[dict]:
        today = date.today()
        countdowns = await self.storage.get_upcoming_countdowns()
        reminders = []

        for cd in countdowns:
            target = datetime.fromisoformat(cd["target_date"]).date()
            days_left = (target - today).days
            if days_left in cd["reminder_days"]:
                reminders.append({
                    "countdown": cd,
                    "days_left": days_left,
                    "message": f"还有 {days_left} 天：{cd['title']}"
                })

        passed = await self.storage.get_recently_passed_countdowns(days=7)
        for cd in passed:
            reminders.append({
                "countdown": cd,
                "is_feedback": True,
                "message": f"回顾：{cd['title']}那天过得怎么样？"
            })

        return reminders
