"""SQLite存储层"""
import json
import uuid
from datetime import datetime, timedelta
from typing import Optional, List
import aiosqlite


class SQLiteStorage:
    """SQLite存储 - 包含sessions和providers表"""

    def __init__(self, db_path: str = "diary.db"):
        self.db_path = db_path

    async def init_db(self):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    messages TEXT NOT NULL,
                    summary TEXT,
                    summary_edited INTEGER DEFAULT 0,
                    status TEXT DEFAULT 'active',
                    tags TEXT DEFAULT '[]'
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS llm_providers (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    api_key TEXT NOT NULL,
                    base_url TEXT NOT NULL,
                    model TEXT NOT NULL,
                    priority INTEGER DEFAULT 0,
                    is_active INTEGER DEFAULT 1,
                    quota_remaining INTEGER,
                    quota_used INTEGER DEFAULT 0,
                    last_used_at TEXT,
                    last_error TEXT,
                    last_error_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS tags (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    color TEXT
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS goals (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    description TEXT,
                    goal_type TEXT NOT NULL,
                    target_date TEXT,
                    progress INTEGER DEFAULT 0,
                    key_results TEXT,
                    status TEXT DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS key_results (
                    id TEXT PRIMARY KEY,
                    goal_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    target_value INTEGER DEFAULT 0,
                    current_value INTEGER DEFAULT 0,
                    unit TEXT DEFAULT '',
                    FOREIGN KEY (goal_id) REFERENCES goals(id)
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS countdowns (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    target_date TEXT NOT NULL,
                    reminder_days TEXT,
                    auto_created INTEGER DEFAULT 0,
                    source_session TEXT,
                    status TEXT DEFAULT 'upcoming',
                    feedback TEXT,
                    created_at TEXT NOT NULL
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS user_preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS timeslots (
                    id TEXT PRIMARY KEY,
                    date TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    activity TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            await db.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
                    session_id, role, content, created_date,
                    tokenize='unicode61'
                )
            """)
            await db.commit()

    async def create_session(self) -> str:
        session_id = str(uuid.uuid4())
        now = datetime.now().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT INTO sessions (id, created_at, messages, status) VALUES (?, ?, ?, ?)",
                (session_id, now, "[]", "active")
            )
            await db.commit()
        return session_id

    async def get_session(self, session_id: str) -> Optional[dict]:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
            row = await cursor.fetchone()
        if not row:
            return None
        return {
            "id": row[0],
            "created_at": row[1],
            "messages": json.loads(row[2]),
            "summary": row[3],
            "summary_edited": bool(row[4]),
            "status": row[5],
            "tags": json.loads(row[6])
        }

    async def update_session(self, session: dict):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE sessions SET messages = ?, summary = ?, summary_edited = ?, status = ?, tags = ?
                WHERE id = ?
            """, (
                json.dumps(session["messages"], ensure_ascii=False),
                session.get("summary"),
                int(session.get("summary_edited", False)),
                session["status"],
                json.dumps(session["tags"], ensure_ascii=False),
                session["id"]
            ))
            await db.commit()

    async def search_messages(
        self, query: str, tag: str = None, date_from: str = None,
        date_to: str = None, limit: int = 20
    ) -> List[dict]:
        """Search across all session messages using LIKE for CJK + Latin support."""
        async with aiosqlite.connect(self.db_path) as db:
            conditions = ["messages LIKE ?"]
            params = [f"%{query}%"]

            if tag:
                conditions.append("tags LIKE ?")
                params.append(f'%"{tag}"%')

            if date_from:
                conditions.append("date(created_at) >= ?")
                params.append(date_from)
            if date_to:
                conditions.append("date(created_at) <= ?")
                params.append(date_to)

            where = " AND ".join(conditions)
            sql = (
                "SELECT id, created_at, messages, tags FROM sessions "
                f"WHERE ({where}) AND messages != '[]' "
                "ORDER BY created_at DESC LIMIT ?"
            )
            params.append(limit)

            cursor = await db.execute(sql, params)
            rows = await cursor.fetchall()

        results = []
        for row in rows:
            session_id = row[0]
            created_date = row[1][:10]
            messages = json.loads(row[2])
            tags = json.loads(row[3]) if row[3] else []
            for msg in messages:
                content = msg.get("content", "")
                if query.lower() in content.lower():
                    results.append({
                        "session_id": session_id,
                        "role": msg.get("role", ""),
                        "content": content,
                        "date": created_date,
                        "tags": tags,
                    })
                    if len(results) >= limit:
                        break
            if len(results) >= limit:
                break

        return results

    async def update_summary_by_date(self, date_str: str, new_summary: str) -> bool:
        """更新指定日期最新归档会话的摘要"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                SELECT id FROM sessions
                WHERE status = 'archived' AND date(created_at) = ?
                ORDER BY created_at DESC LIMIT 1
            """, (date_str,))
            row = await cursor.fetchone()
            if not row:
                return False
            session_id = row[0]
            await db.execute("""
                UPDATE sessions SET summary = ?, summary_edited = 1 WHERE id = ?
            """, (new_summary, session_id))
            await db.commit()
            return True

    async def add_provider(self, provider: dict):
        now = datetime.now().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO llm_providers (id, name, api_key, base_url, model, priority, is_active, quota_remaining, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                provider["id"], provider["name"], provider["api_key"], provider["base_url"],
                provider["model"], provider["priority"], int(provider["is_active"]),
                provider.get("quota_remaining"), now, now
            ))
            await db.commit()

    async def get_active_providers(self) -> List[dict]:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                SELECT * FROM llm_providers WHERE is_active = 1 ORDER BY priority
            """)
            rows = await cursor.fetchall()
        providers = []
        for row in rows:
            providers.append({
                "id": row[0],
                "name": row[1],
                "api_key": row[2],
                "base_url": row[3],
                "model": row[4],
                "priority": row[5],
                "is_active": bool(row[6]),
                "quota_remaining": row[7],
                "quota_used": row[8],
                "last_used_at": row[9],
                "last_error": row[10],
                "last_error_at": row[11],
                "created_at": row[12],
                "updated_at": row[13]
            })
        return providers

    async def mark_provider_success(self, provider_id: str):
        now = datetime.now().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE llm_providers SET last_used_at = ?, last_error = NULL, last_error_at = NULL, updated_at = ?
                WHERE id = ?
            """, (now, now, provider_id))
            await db.commit()

    async def mark_provider_error(self, provider_id: str, error_type: str, error_msg: str):
        now = datetime.now().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE llm_providers SET last_error = ?, last_error_at = ?, updated_at = ?
                WHERE id = ?
            """, (f"{error_type}: {error_msg}", now, now, provider_id))
            if error_type == "quota":
                await db.execute("UPDATE llm_providers SET is_active = 0 WHERE id = ?", (provider_id,))
            await db.commit()

    async def add_goal(self, goal: dict) -> str:
        goal_id = str(uuid.uuid4())
        now = datetime.now().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO goals (id, title, description, goal_type, target_date, progress, key_results, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                goal_id, goal["title"], goal.get("description", ""), goal["goal_type"],
                goal.get("target_date"), goal.get("progress", 0),
                json.dumps(goal.get("key_results", []), ensure_ascii=False), "active", now, now
            ))
            await db.commit()
        return goal_id

    async def get_goals(self, goal_type: str = None, status: str = None) -> List[dict]:
        async with aiosqlite.connect(self.db_path) as db:
            query = "SELECT * FROM goals WHERE 1=1"
            params = []
            if goal_type:
                query += " AND goal_type = ?"
                params.append(goal_type)
            if status:
                query += " AND status = ?"
                params.append(status)
            cursor = await db.execute(query, params)
            rows = await cursor.fetchall()
        return [self._row_to_goal(row) for row in rows]

    def _row_to_goal(self, row) -> dict:
        return {
            "id": row[0],
            "title": row[1],
            "description": row[2],
            "goal_type": row[3],
            "target_date": row[4],
            "progress": row[5],
            "key_results": json.loads(row[6] or "[]"),
            "status": row[7],
            "created_at": row[8],
            "updated_at": row[9]
        }

    async def update_goal_progress(self, goal_id: str, progress: int):
        now = datetime.now().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE goals SET progress = ?, updated_at = ? WHERE id = ?", (progress, now, goal_id))
            await db.commit()

    async def delete_goal_by_title(self, title: str) -> bool:
        """删除匹配标题的活跃目标（LIKE 模糊搜索）。"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM goals WHERE status = 'active' AND title LIKE ?",
                (f"%{title}%",)
            )
            await db.commit()
            return cursor.rowcount > 0

    async def get_goal_by_title(self, title: str) -> Optional[dict]:
        """按标题查找活跃目标。"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT * FROM goals WHERE status = 'active' AND title LIKE ? ORDER BY created_at DESC LIMIT 1",
                (f"%{title}%",)
            )
            row = await cursor.fetchone()
        return self._row_to_goal(row) if row else None

    async def delete_countdown_by_title(self, title: str) -> bool:
        """删除匹配标题的倒数日（LIKE 模糊搜索）。"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM countdowns WHERE status = 'upcoming' AND title LIKE ?",
                (f"%{title}%",)
            )
            await db.commit()
            return cursor.rowcount > 0

    async def add_countdown(self, countdown: dict) -> str:
        cd_id = str(uuid.uuid4())
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO countdowns (id, title, target_date, reminder_days, auto_created, source_session, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                cd_id, countdown["title"], countdown["target_date"],
                json.dumps(countdown.get("reminder_days", [7, 3, 1]), ensure_ascii=False),
                int(countdown.get("auto_created", False)),
                countdown.get("source_session"), "upcoming", datetime.now().isoformat()
            ))
            await db.commit()
        return cd_id

    async def get_upcoming_countdowns(self) -> List[dict]:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT * FROM countdowns WHERE status = 'upcoming' ORDER BY target_date")
            rows = await cursor.fetchall()
        return [self._row_to_countdown(row) for row in rows]

    async def get_recently_passed_countdowns(self, days: int = 7) -> List[dict]:
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                SELECT * FROM countdowns WHERE status = 'passed' AND target_date > ? ORDER BY target_date DESC
            """, (cutoff,))
            rows = await cursor.fetchall()
        return [self._row_to_countdown(row) for row in rows]

    def _row_to_countdown(self, row) -> dict:
        return {
            "id": row[0],
            "title": row[1],
            "target_date": row[2],
            "reminder_days": json.loads(row[3] or "[7,3,1]"),
            "auto_created": bool(row[4]),
            "source_session": row[5],
            "status": row[6],
            "feedback": row[7],
            "created_at": row[8]
        }

    async def get_all_tags(self) -> List[str]:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT name FROM tags ORDER BY name")
            rows = await cursor.fetchall()
        return [row[0] for row in rows]

    async def add_tag(self, name: str, color: str = None):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("INSERT OR IGNORE INTO tags (id, name, color) VALUES (?, ?, ?)",
                        (str(uuid.uuid4()), name, color))
            await db.commit()

    async def set_preference(self, key: str, value: str):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("INSERT OR REPLACE INTO user_preferences (key, value) VALUES (?, ?)", (key, value))
            await db.commit()

    async def get_preference(self, key: str, default: str = None) -> Optional[str]:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT value FROM user_preferences WHERE key = ?", (key,))
            row = await cursor.fetchone()
        return row[0] if row else default

    async def get_all_providers(self) -> List[dict]:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT * FROM llm_providers ORDER BY priority")
            rows = await cursor.fetchall()
        providers = []
        for row in rows:
            providers.append({
                "id": row[0], "name": row[1], "api_key": row[2], "base_url": row[3],
                "model": row[4], "priority": row[5], "is_active": bool(row[6]),
                "quota_remaining": row[7], "quota_used": row[8],
                "last_used_at": row[9], "last_error": row[10], "last_error_at": row[11],
                "created_at": row[12], "updated_at": row[13]
            })
        return providers

    async def delete_provider_by_name(self, name: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("DELETE FROM llm_providers WHERE name = ?", (name,))
            await db.commit()
            return cursor.rowcount > 0

    async def enable_provider_by_name(self, name: str) -> bool:
        """重新启用被禁用的Provider"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                UPDATE llm_providers SET is_active = 1, last_error = NULL, updated_at = ?
                WHERE name = ?
            """, (datetime.now().isoformat(), name))
            await db.commit()
            return cursor.rowcount > 0

    async def get_archived_sessions(self, limit: int = 20, date_str: str = None) -> List[dict]:
        """获取已归档会话列表，或指定日期的会话"""
        async with aiosqlite.connect(self.db_path) as db:
            if date_str:
                cursor = await db.execute("""
                    SELECT * FROM sessions WHERE status = 'archived'
                    AND date(created_at) = ? ORDER BY created_at DESC LIMIT 3
                """, (date_str,))
            else:
                cursor = await db.execute("""
                    SELECT * FROM sessions WHERE status = 'archived'
                    ORDER BY created_at DESC LIMIT ?
                """, (limit,))
            rows = await cursor.fetchall()
        return [self._row_to_session(row) for row in rows]

    async def get_sessions_by_date(self, date_str: str) -> List[dict]:
        """获取指定日期的所有会话（包括活跃和归档）"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                SELECT * FROM sessions WHERE date(created_at) = ? ORDER BY created_at DESC
            """, (date_str,))
            rows = await cursor.fetchall()
        return [self._row_to_session(row) for row in rows]

    def _row_to_session(self, row) -> dict:
        return {
            "id": row[0], "created_at": row[1],
            "messages": json.loads(row[2]), "summary": row[3],
            "summary_edited": bool(row[4]), "status": row[5],
            "tags": json.loads(row[6])
        }

    async def get_distinct_diary_dates(self, limit: int = 30) -> List[str]:
        """获取有日记的日期列表（归档会话的日期，去重）"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                SELECT DISTINCT date(created_at) as diary_date
                FROM sessions WHERE status = 'archived'
                ORDER BY diary_date DESC LIMIT ?
            """, (limit,))
            rows = await cursor.fetchall()
        return [row[0] for row in rows]

    async def get_recent_summaries(self, limit: int = 5) -> List[dict]:
        """获取最近归档会话的摘要（用于AI记忆上下文，只返回日期和摘要）"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                SELECT created_at, summary, tags FROM sessions
                WHERE status = 'archived' AND summary IS NOT NULL
                ORDER BY created_at DESC LIMIT ?
            """, (limit,))
            rows = await cursor.fetchall()
        return [{"date": row[0], "summary": row[1], "tags": json.loads(row[2] or "[]")} for row in rows]

    async def get_all_summaries(self, limit: int = 50) -> List[dict]:
        """获取所有归档会话的摘要列表（用于用户浏览）"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                SELECT created_at, summary, tags FROM sessions
                WHERE status = 'archived' AND summary IS NOT NULL
                ORDER BY created_at DESC LIMIT ?
            """, (limit,))
            rows = await cursor.fetchall()
        return [{"date": row[0], "summary": row[1], "tags": json.loads(row[2] or "[]")} for row in rows]

    async def get_active_session(self) -> Optional[dict]:
        """获取最近的一个活跃（未归档）会话"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                SELECT * FROM sessions WHERE status = 'active' ORDER BY created_at DESC LIMIT 1
            """)
            row = await cursor.fetchone()
        if not row:
            return None
        return {
            "id": row[0],
            "created_at": row[1],
            "messages": json.loads(row[2]),
            "summary": row[3],
            "summary_edited": bool(row[4]),
            "status": row[5],
            "tags": json.loads(row[6])
        }

    async def abandon_empty_sessions(self):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE sessions SET status = 'abandoned'
                WHERE status = 'active' AND messages = '[]'
            """)
            await db.commit()

    async def abandon_session(self, session_id: str):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE sessions SET status = 'abandoned' WHERE id = ?",
                (session_id,),
            )
            await db.commit()

    async def upsert_timeslot(self, date: str, start_time: str, end_time: str, activity: str):
        now = datetime.now().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT id FROM timeslots WHERE date = ? AND start_time = ?",
                (date, start_time),
            )
            row = await cursor.fetchone()
            if row:
                await db.execute(
                    "UPDATE timeslots SET end_time = ?, activity = ?, updated_at = ? WHERE id = ?",
                    (end_time, activity, now, row[0]),
                )
            else:
                slot_id = str(uuid.uuid4())
                await db.execute(
                    "INSERT INTO timeslots (id, date, start_time, end_time, activity, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (slot_id, date, start_time, end_time, activity, now, now),
                )
            await db.commit()

    async def clear_timeslot(self, date: str, start_time: str, end_time: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM timeslots WHERE date = ? AND start_time = ? AND end_time = ?",
                (date, start_time, end_time),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def get_today_timeslots(self, date: str) -> list[dict]:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT start_time, end_time, activity FROM timeslots WHERE date = ? ORDER BY start_time",
                (date,),
            )
            rows = await cursor.fetchall()
        return [{"start_time": r[0], "end_time": r[1], "activity": r[2]} for r in rows]

    async def get_writing_stats(self) -> dict:
        async with aiosqlite.connect(self.db_path) as db:
            today = datetime.now().strftime("%Y-%m")
            cursor = await db.execute("""
                SELECT COUNT(*) FROM sessions
                WHERE status = 'archived' AND strftime('%Y-%m', created_at) = ?
            """, (today,))
            row = await cursor.fetchone()
            month_count = row[0] if row else 0

            cursor = await db.execute("""
                SELECT date(created_at) FROM sessions
                WHERE status = 'archived' ORDER BY created_at DESC LIMIT 1
            """)
            row = await cursor.fetchone()
            last_date = row[0] if row else None

        return {"month_count": month_count, "last_date": last_date}
