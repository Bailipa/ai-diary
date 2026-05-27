"""Tag service — tag CRUD."""
from typing import List


class TagService:
    """标签服务"""

    def __init__(self, storage):
        self.storage = storage

    async def create_tag(self, name: str, color: str = None):
        await self.storage.add_tag(name, color)

    async def list_all_tags(self) -> List[str]:
        return await self.storage.get_all_tags()
