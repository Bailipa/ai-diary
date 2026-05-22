"""目标管理器"""
from typing import List, Optional
from datetime import date, datetime


class GoalManager:
    """目标管理器"""

    def __init__(self, storage):
        self.storage = storage

    async def create_goal(self, title: str, goal_type: str, description: str = "",
                          target_date: str = None, key_results: List[dict] = None) -> str:
        goal = {
            "title": title,
            "description": description,
            "goal_type": goal_type,
            "target_date": target_date,
            "progress": 0,
            "key_results": key_results or []
        }
        return await self.storage.add_goal(goal)

    async def list_goals(self, goal_type: str = None, status: str = None) -> List[dict]:
        return await self.storage.get_goals(goal_type, status)

    async def update_progress(self, goal_id: str, progress: int):
        await self.storage.update_goal_progress(goal_id, progress)

    async def update_progress_by_title(self, title: str, progress: int) -> bool:
        """按标题查找并更新目标进度。返回 True 表示成功。"""
        goal = await self.storage.get_goal_by_title(title)
        if not goal:
            return False
        await self.storage.update_goal_progress(goal["id"], progress)
        return True

    async def delete_goal(self, title: str) -> bool:
        """删除匹配标题的目标。返回是否成功删除。"""
        return await self.storage.delete_goal_by_title(title)

    async def get_active_goals_for_ai(self) -> List[dict]:
        goals = await self.storage.get_goals(status="active")
        result = []
        for g in goals:
            days_left = ""
            if g.get("target_date"):
                target = datetime.fromisoformat(g["target_date"]).date()
                remaining = (target - date.today()).days
                days_left = f"（还剩{remaining}天）"
            result.append({
                "title": g["title"],
                "type": g["goal_type"],
                "progress": g["progress"],
                "days_left": days_left
            })
        return result
