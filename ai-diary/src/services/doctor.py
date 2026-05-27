"""Doctor service — health checks for the entire application stack."""
from pathlib import Path


class DoctorService:
    """Runs health checks on DB, config, providers, and prompts.

    Pure logic — no Textual dependency. Returns structured diagnostics."""

    def __init__(self, storage, llm_pool, config_path: str, diary_dir: str, prompts_path: str):
        self.storage = storage
        self.llm_pool = llm_pool
        self.config_path = Path(config_path)
        self.diary_dir = Path(diary_dir)
        self.prompts_path = Path(prompts_path)

    async def check_all(self) -> dict:
        return {
            "database": await self._check_database(),
            "config": self._check_config(),
            "diary_dir": self._check_diary_dir(),
            "providers": await self._check_providers(),
            "prompts": self._check_prompts(),
        }

    async def _check_database(self) -> dict:
        try:
            archived = await self.storage.get_archived_sessions(limit=1)
            active = await self.storage.get_active_session()
            count = len(archived) + (1 if active else 0)
            return {"ok": True, "message": f"connected ({count}+ sessions)", "sessions": count}
        except Exception as e:
            return {"ok": False, "message": str(e)[:120]}

    def _check_config(self) -> dict:
        if self.config_path.exists():
            return {"ok": True, "message": str(self.config_path)}
        return {"ok": False, "message": "config.json not found"}

    def _check_diary_dir(self) -> dict:
        if self.diary_dir.exists():
            count = len(list(self.diary_dir.glob("*.txt")))
            return {"ok": True, "message": f"{self.diary_dir} ({count} files)"}
        return {"ok": False, "message": "diary dir not found"}

    async def _check_providers(self) -> dict:
        try:
            active = await self.llm_pool.get_active_providers()
        except Exception:
            return {"ok": False, "message": "failed to query providers"}
        if not active:
            return {"ok": False, "message": "no active providers"}
        details = []
        for p in active:
            details.append(f"{p['name']} ({p['model']})")
        return {"ok": True, "message": ", ".join(details), "providers": details}

    def _check_prompts(self) -> dict:
        prompts_dir = self.prompts_path.parent if self.prompts_path.suffix == ".json" else self.prompts_path
        if prompts_dir.exists():
            md_files = list(prompts_dir.glob("*.md"))
            json_file = prompts_dir / "prompts.json"
            if md_files:
                names = [f.stem for f in md_files]
                return {"ok": True, "message": f"{prompts_dir} ({', '.join(names)})"}
            if json_file.exists():
                return {"ok": True, "message": str(json_file)}
            return {"ok": False, "message": "no prompts found"}
        return {"ok": False, "message": f"prompts dir not found: {prompts_dir}"}
