"""Provider管理服务 — 从 app.py _parse_provider_input + _handle_provider_command 抽取"""
import logging
import re
import uuid
from typing import Optional

logger = logging.getLogger("ai_diary.provider")


class ProviderService:
    def __init__(self, storage, llm_pool):
        self.storage = storage
        self.llm_pool = llm_pool

    async def parse_input(self, text: str) -> Optional[dict]:
        """解析Provider输入，返回provider字典或None（失败时）"""
        name = None
        api_key = None
        base_url = None
        model = None
        priority = 0

        kv_pattern = re.findall(r'(\w+)\s*=\s*(\S+)', text)
        for key, val in kv_pattern:
            key_lower = key.lower()
            if key_lower in ('name', 'provider', 'provider_name'):
                name = val
            elif key_lower in ('key', 'api_key', 'apikey'):
                api_key = val
            elif key_lower in ('url', 'base_url', 'endpoint'):
                base_url = val
            elif key_lower == 'model':
                model = val
            elif key_lower in ('priority', 'pri'):
                try:
                    priority = int(val)
                except ValueError:
                    pass

        if not name:
            parts = [p.strip() for p in text.split("|")]
            if len(parts) >= 4:
                name = parts[0]
                base_url = parts[1]
                api_key = parts[2]
                model = parts[3]
                if len(parts) >= 5:
                    try:
                        priority = int(parts[4])
                    except ValueError:
                        pass

        if not name or not api_key or not base_url or not model:
            return None

        base_url = base_url.rstrip("/")
        if base_url.endswith("/chat/completions"):
            base_url = base_url[:-len("/chat/completions")]

        return {
            "id": str(uuid.uuid4()),
            "name": name,
            "api_key": api_key,
            "base_url": base_url,
            "model": model,
            "priority": priority,
            "is_active": True,
            "quota_remaining": None,
        }

    async def add_provider(self, provider: dict) -> dict:
        """添加Provider，返回 {"ok": True} 或 {"ok": False, "error": ...}"""
        try:
            await self.storage.add_provider(provider)
            logger.info("Provider added: %s (%s)", provider["name"], provider["model"])
            return {"ok": True, "provider": provider}
        except Exception as e:
            logger.warning("Failed to add provider %s: %s", provider.get("name", "?"), e)
            err_msg = str(e)
            if "UNIQUE constraint" in err_msg:
                err_msg = f"Provider名称 '{provider['name']}' 已存在。请使用不同的名称。"
            return {"ok": False, "error": err_msg}

    async def list_providers(self) -> list[dict]:
        return await self.storage.get_all_providers()

    async def delete_provider(self, name: str) -> bool:
        return await self.storage.delete_provider_by_name(name)

    async def enable_provider(self, name: str) -> bool:
        return await self.storage.enable_provider_by_name(name)

    async def test_provider(self) -> dict:
        """测试第一个active provider，返回 {"ok": True, "result": ..., "provider": ...} 或错误信息"""
        providers = await self.llm_pool.get_active_providers()
        if not providers:
            return {"ok": False, "error": "没有启用的Provider"}

        p = providers[0]
        try:
            test_messages = [{"role": "user", "content": "Reply with 'OK' only."}]
            result = await self.llm_pool.chat(test_messages)
            return {"ok": True, "result": result, "provider": p}
        except Exception as e:
            cause = e.__cause__ or e
            err_msg = str(e)
            if hasattr(cause, 'response') and cause is not e:
                try:
                    err_msg = f"HTTP {cause.response.status_code}: {cause.response.text[:300]}"
                except Exception:
                    pass
            return {"ok": False, "error": err_msg, "provider": p}
