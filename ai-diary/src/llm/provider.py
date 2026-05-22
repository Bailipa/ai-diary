"""LLM Provider 数据模型"""
from dataclasses import dataclass
from typing import Optional
from datetime import datetime


@dataclass
class LlmProvider:
    """LLM Provider 配置"""
    id: str
    name: str
    api_key: str
    base_url: str
    model: str
    priority: int
    is_active: bool
    quota_remaining: Optional[int]
    quota_used: int
    last_used_at: Optional[datetime]
    last_error: Optional[str]
    last_error_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    @staticmethod
    def from_dict(d: dict) -> "LlmProvider":
        """从字典创建"""
        return LlmProvider(
            id=d["id"],
            name=d["name"],
            api_key=d["api_key"],
            base_url=d["base_url"],
            model=d["model"],
            priority=d["priority"],
            is_active=d["is_active"],
            quota_remaining=d.get("quota_remaining"),
            quota_used=d.get("quota_used", 0),
            last_used_at=d.get("last_used_at"),
            last_error=d.get("last_error"),
            last_error_at=d.get("last_error_at"),
            created_at=d.get("created_at", datetime.now().isoformat()),
            updated_at=d.get("updated_at", datetime.now().isoformat())
        )