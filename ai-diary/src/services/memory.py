"""Memory service — wraps mem0 for persistent fact extraction and semantic search."""
import logging
from pathlib import Path
from mem0 import Memory
import httpx

logger = logging.getLogger("ai_diary.memory")


class MemoryService:
    """Persistent memory layer powered by mem0.

    Extracts structured facts from conversations using LLM,
    stores them with vector embeddings for semantic retrieval.
    """

    def __init__(self, llm_pool, data_dir: str):
        self._llm_pool = llm_pool
        self._data_dir = Path(data_dir)
        self._memory = None
        self._ready = False

    async def _probe_embedder(self, base_url: str, api_key: str, model: str = "text-embedding-3-small") -> bool:
        """Test if the embeddings endpoint is reachable."""
        try:
            url = base_url.rstrip("/") + "/embeddings"
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={"model": model, "input": "test"},
                    timeout=httpx.Timeout(10.0, connect=5.0),
                )
                if resp.status_code == 404:
                    logger.warning("Embeddings endpoint not found at %s — provider may not support it", url)
                    return False
                if resp.status_code >= 400:
                    logger.warning("Embeddings endpoint returned %s at %s", resp.status_code, url)
                    return False
                return True
        except Exception as e:
            logger.debug("Embedder probe failed: %s", e)
            return False

    async def init(self):
        providers = await self._llm_pool.get_active_providers()
        if not providers:
            return

        p = providers[0]
        api_key = p.api_key if hasattr(p, "api_key") else p.get("api_key", "")
        base_url = (p.base_url if hasattr(p, "base_url") else p.get("base_url", "")) or "https://api.openai.com/v1"
        model = (p.model if hasattr(p, "model") else p.get("model", "")) or "gpt-4o-mini"

        qdrant_path = self._data_dir / "qdrant"
        qdrant_path.mkdir(parents=True, exist_ok=True)

        embedder_available = await self._probe_embedder(base_url, api_key, model)
        if not embedder_available:
            logger.warning(
                "Memory service disabled: current provider (%s) doesn't support embeddings. "
                "Mem0 memory will not be available.",
                (p.name if hasattr(p, "name") else p.get("name", "unknown")),
            )
            self._ready = False
            return

        config = {
            "vector_store": {
                "provider": "qdrant",
                "config": {
                    "collection_name": "diary_memories",
                    "embedding_model_dims": 1536,
                    "path": str(qdrant_path),
                    "on_disk": True,
                },
            },
            "llm": {
                "provider": "openai",
                "config": {
                    "model": model,
                    "api_key": api_key,
                    "openai_base_url": base_url,
                },
            },
            "embedder": {
                "provider": "openai",
                "config": {
                    "model": "text-embedding-3-small",
                    "embedding_dims": 1536,
                    "api_key": api_key,
                    "openai_base_url": base_url,
                },
            },
            "history_db_path": str(self._data_dir / "mem0_history.db"),
        }

        try:
            self._memory = Memory.from_config(config_dict=config)
            self._ready = True
            logger.info("Memory service initialized (qdrant=%s)", qdrant_path)
        except Exception as e:
            self._ready = False
            logger.warning("Memory service unavailable: %s", e)

    async def remember(
        self, messages: list, metadata: dict | None = None
    ) -> None:
        if not self._ready:
            return
        try:
            self._memory.add(
                messages, user_id="default", metadata=metadata or {}
            )
        except Exception as e:
            logger.debug("Memory remember failed: %s", e)

    async def recall(self, query: str, top_k: int = 5) -> list[dict]:
        if not self._ready:
            return []
        try:
            results = self._memory.search(query, top_k=top_k, threshold=0.2)
            return results.get("results", [])
        except Exception:
            return []

    async def list_all(self) -> list[dict]:
        if not self._ready:
            return []
        try:
            results = self._memory.get_all()
            return results.get("results", [])
        except Exception:
            return []

    @property
    def ready(self) -> bool:
        return self._ready
