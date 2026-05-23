"""Time schedule manager."""
from datetime import datetime
from typing import Optional

_HOURS = [(f"{h:02d}:00", f"{h:02d}:00") for h in range(24)]

class TimeScheduleManager:
    """管理时间表，提供 CRUD 和侧边栏格式化。"""

    def __init__(self, storage):
        self.storage = storage

    async def upsert(self, start_time: str, end_time: str, activity: str) -> None:
        today = datetime.now().strftime("%Y-%m-%d")
        await self.storage.upsert_timeslot(today, start_time, end_time, activity)

    async def clear(self, start_time: str, end_time: str) -> bool:
        today = datetime.now().strftime("%Y-%m-%d")
        return await self.storage.clear_timeslot(today, start_time, end_time)

    async def list_today(self) -> list[dict]:
        today = datetime.now().strftime("%Y-%m-%d")
        return await self.storage.get_today_timeslots(today)

    @staticmethod
    def format_sidebar(timeslots: list[dict]) -> str:
        if not timeslots:
            return "暂无时间记录"

        slots = sorted(timeslots, key=lambda t: t["start_time"])
        lines = []
        prev_end = None

        for s in slots:
            if prev_end and prev_end != s["start_time"]:
                gap = _time_diff(prev_end, s["start_time"])
                if gap >= 1.0:
                    lines.append("")
            activity = s["activity"]
            if len(activity) > 18:
                activity = activity[:16] + ".."
            lines.append(f"{s['start_time']} {activity}")
            prev_end = s["end_time"]

        return "\n".join(lines[:15])


def _time_diff(a: str, b: str) -> float:
    """hh:mm 差值（小时）。"""
    ah, am = int(a[:2]), int(a[3:5])
    bh, bm = int(b[:2]), int(b[3:5])
    return (bh - ah) + (bm - am) / 60.0
