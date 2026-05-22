"""标签管理器"""
from typing import List


class TagManager:
    """标签管理器"""

    def __init__(self, storage):
        self.storage = storage

    async def create_tag(self, name: str, color: str = None):
        await self.storage.add_tag(name, color)

    async def list_all_tags(self) -> List[str]:
        return await self.storage.get_all_tags()
