# AI日记软件 - 项目计划文档

## 1. 项目概述

### 1.1 项目背景

做一个本地运行的AI日记软件，通过与AI对话的形式进行日记记录，最后自动总结归档。

核心特点：
- 本地运行，保护隐私（无需密码）
- AI主动提问引导
- **LLM池**：支持多Provider（OpenAI/火山方舟/DeepSeek/Ollama等），故障转移
- 双存储：SQLite查询 + txt归档
- 标签分类系统
- 归档时支持手动编辑总结

### 1.2 需求对齐

| 需求项 | 选择 |
|--------|------|
| 技术栈 | Python + CLI/TUI |
| LLM来源 | **LLM池**（自定义接口：火山方舟、DeepSeek等） |
| 存储方案 | SQLite + txt (两者都要) |
| UI形式 | 命令行/TUI (textual) |
| 核心流程 | AI主动提问引导 |
| 标签分类 | 需要 |
| 手动编辑 | 需要（用户可选择是否手动编辑） |
| 密码保护 | 不需要（本地使用） |

---

## 2. 技术选型

| 层级 | 技术选型 | 说明 |
|------|----------|------|
| TUI框架 | `textual` v8+ | 现代异步TUI，支持CSS布局 |
| LLM调用 | **自定义LLM池** (基于参考设计) | 支持任意OpenAI兼容API |
| 数据存储 | SQLite + txt | SQLite查询 + txt归档 |
| 配置管理 | JSON文件 + SQLite | API配置存SQLite，运行时配置存JSON |
| HTTP客户端 | `httpx` | 异步HTTP，用于调用LLM API |

---

## 3. LLM池设计（核心特性）

参考自 `~/downloads/web_compressed/src/lib/llmPool.ts`

### 3.1 设计原则

- **多Provider支持**：支持任意OpenAI兼容API（火山方舟、DeepSeek、OpenAI、Claude等）
- **故障转移**：当一个Provider失败时自动切换到下一个
- **配额管理**：支持配额限制，额度用尽自动切换
- **优先级机制**：按优先级排序，优先使用高优先级Provider

### 3.2 数据模型

```python
# src/llm/provider.py
from dataclasses import dataclass
from typing import Optional
from datetime import datetime

@dataclass
class LlmProvider:
    """LLM Provider 配置"""
    id: str
    name: str                    # 显示名称，如"火山方舟"、"DeepSeek"
    api_key: str                 # API密钥
    base_url: str               # API地址，如 https://ark.cn-beijing.volces.com/api/v3
    model: str                  # 模型名称，如 doubao-pro-32k
    priority: int               # 优先级，数字越小越优先
    is_active: bool             # 是否启用
    quota_remaining: Optional[int]  # 剩余配额，手动配置，NULL表示无限制
    quota_used: int             # 已使用配额（仅记录，不自动扣减）
    last_used_at: Optional[datetime]
    last_error: Optional[str]   # 上次错误信息
    last_error_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    # 配额说明：quota_remaining需用户在各平台控制台查看后手动输入
    # - OpenAI: https://platform.openai.com/account/usage
    # - 火山方舟: https://console.volcengine.com/ark/overview
    # - DeepSeek: https://platform.deepseek.com/overview
    # - 硅基流动: https://cloud.siliconflow.cn/overview
    # - OpenRouter: https://openrouter.ai/account
```

### 3.3 Provider表结构

```sql
-- LlmApiProvider 表
CREATE TABLE IF NOT EXISTS llm_providers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    api_key TEXT NOT NULL,
    base_url TEXT NOT NULL DEFAULT 'https://api.openai.com/v1',
    model TEXT NOT NULL DEFAULT 'gpt-4o-mini',
    priority INTEGER NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT 1,
    quota_remaining INTEGER,
    quota_used INTEGER NOT NULL DEFAULT 0,
    last_used_at DATETIME,
    last_error TEXT,
    last_error_at DATETIME,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_providers_active_priority 
ON llm_providers (is_active, priority);
```

### 3.4 错误类型判断

```python
# src/llm/error_handler.py

def is_quota_error(err: Exception) -> bool:
    """配额不足错误"""
    return (
        err.status in [402, 429] or
        'insufficient_quota' in str(err).lower() or
        'quota' in str(err).lower() or
        '配额不足' in str(err) or
        '额度' in str(err)
    )

def is_rate_limit_error(err: Exception) -> bool:
    """速率限制错误"""
    return (
        err.status == 429 or
        'rate_limit' in str(err).lower() or
        'too_many_requests' in str(err).lower()
    )

def is_connection_error(err: Exception) -> bool:
    """连接错误"""
    message = str(err).lower()
    return any(keyword in message for keyword in [
        'connection', 'timeout', 'network', 
        'certificate', 'ssl', 'refused', 'not_found'
    ])
```

### 3.5 LLM池核心逻辑

```python
# src/llm/pool.py
import httpx
import asyncio
from typing import AsyncIterator
import json

class LlmPool:
    """LLM连接池 + 故障转移"""

    def __init__(self, storage):
        self.storage = storage

    async def get_active_providers(self) -> list[LlmProvider]:
        """获取所有启用的Provider，按优先级排序"""
        return self.storage.get_active_providers()

    async def _with_retry(self, func, *args, max_retries: int = 3, **kwargs):
        """带重试的调用（指数退避）"""
        retryable_errors = (429, 500, 502, 503, 504)
        for attempt in range(max_retries):
            try:
                return await func(*args, **kwargs)
            except httpx.HTTPStatusError as e:
                if e.response.status_code in retryable_errors and attempt < max_retries - 1:
                    wait_time = 2 ** attempt
                    await asyncio.sleep(wait_time)
                    continue
                raise
            except (httpx.TimeoutException, httpx.ConnectError) as e:
                if attempt < max_retries - 1:
                    wait_time = 2 ** attempt
                    await asyncio.sleep(wait_time)
                    continue
                raise
        raise Exception("重试次数耗尽")

    async def _call_provider(self, provider: LlmProvider, messages: list[dict], **options) -> str:
        """调用单个Provider，带重试机制"""
        return await self._with_retry(
            self._do_call_provider,
            provider, messages, **options
        )

    async def _do_call_provider(self, provider: LlmProvider, messages: list[dict], **options) -> str:
        """实际执行API调用（无重试）"""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{provider.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {provider.api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": provider.model,
                    "messages": messages,
                    "stream": False,
                    **options
                },
                timeout=60.0
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]

    async def chat(self, messages: list[dict], **options) -> str:
        """发送聊天请求，失败自动切换Provider"""
        providers = await self.get_active_providers()
        last_error = None

        for provider in providers:
            if provider.quota_remaining is not None and provider.quota_remaining <= 0:
                continue

            try:
                result = await self._call_provider(provider, messages, **options)
                return result
            except Exception as e:
                last_error = e
                await self._handle_provider_error(provider, e)
                continue

        raise Exception(f"所有Provider均失败: {last_error}")

    async def stream_chat(self, messages: list[dict], **options) -> AsyncIterator[str]:
        """流式聊天请求，失败自动切换Provider"""
        options = {**options, "stream": True}  # 强制开启流式
        providers = await self.get_active_providers()

        for provider in providers:
            if provider.quota_remaining is not None and provider.quota_remaining <= 0:
                continue

            try:
                async for chunk in self._stream_provider(provider, messages, **options):
                    yield chunk
                return
            except Exception as e:
                await self._handle_provider_error(provider, e)
                continue

        raise Exception("所有Provider均失败")

    async def _stream_provider(self, provider: LlmProvider, messages: list[dict], **options) -> AsyncIterator[str]:
        """调用单个Provider（流式）"""
        async with httpx.AsyncClient() as client:
            async with client.stream(
                "POST",
                f"{provider.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {provider.api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": provider.model,
                    "messages": messages,
                    **options
                },
                timeout=60.0
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line.startswith("data: "):
                        data = line[6:]
                        if data == "[DONE]":
                            return
                        chunk = json.loads(data)
                        if "choices" in chunk and chunk["choices"]:
                            content = chunk["choices"][0].get("delta", {}).get("content")
                            if content:
                                yield content

    async def _handle_provider_error(self, provider: LlmProvider, err: Exception):
        """处理Provider错误，更新状态"""
        error_type = self._classify_error(err)
        await self.storage.mark_provider_error(provider.id, error_type, str(err))
```

### 3.6 配置格式

```json
// providers.json - LLM Provider配置（在SQLite中管理，也可导出JSON）
[
  {
    "id": "provider-001",
    "name": "火山方舟（默认）",
    "api_key": "xxxxx",
    "base_url": "https://ark.cn-beijing.volces.com/api/v3",
    "model": "doubao-pro-32k",
    "priority": 0,
    "is_active": true,
    "quota_remaining": 100000
  },
  {
    "id": "provider-002",
    "name": "DeepSeek",
    "api_key": "xxxxx",
    "base_url": "https://api.deepseek.com/v1",
    "model": "deepseek-chat",
    "priority": 1,
    "is_active": true,
    "quota_remaining": null
  },
  {
    "id": "provider-003",
    "name": "OpenAI",
    "api_key": "sk-xxxxx",
    "base_url": "https://api.openai.com/v1",
    "model": "gpt-4o-mini",
    "priority": 2,
    "is_active": false,
    "quota_remaining": null
  }
]
```

---

## 4. 架构设计

### 4.1 整体架构

```
┌─────────────────────────────────────────────────────────┐
│                      CLI/TUI 层                         │
│                  (textual / prompt_toolkit)             │
└─────────────────────┬───────────────────────────────────┘
                      │
┌─────────────────────▼───────────────────────────────────┐
│                    业务逻辑层                            │
│  ┌─────────────┐  ┌─────────────┐  ┌───────────────┐  │
│  │ 会话管理器   │  │ Prompt引擎   │  │ 归档总结器    │  │
│  │ (Session)   │  │ (引导对话)   │  │ (summary)     │  │
│  └─────────────┘  └─────────────┘  └───────────────┘  │
│  ┌─────────────┐  ┌─────────────┐                      │
│  │ 标签管理器   │  │ 编辑器       │                      │
│  │ (Tags)      │  │ (手动编辑)   │                      │
│  └─────────────┘  └─────────────┘                      │
└─────────────────────┬───────────────────────────────────┘
                      │
┌─────────────────────▼───────────────────────────────────┐
│                    LLM 池层                             │
│  ┌─────────────────────────────────────────────────────┐ │
│  │              LlmPool (故障转移)                     │ │
│  │  - Provider管理   - 错误处理   - 配额管理          │ │
│  └─────────────────────┬─────────────────────────────┘ │
└─────────────────────────┬───────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────┐
│                    数据存储层                            │
│  ┌─────────────┐  ┌─────────────┐  ┌───────────────┐  │
│  │ SQLite      │  │ txt归档     │  │ providers.json│  │
│  │ (查询/统计) │  │ (备份/导出) │  │ (API配置)     │  │
│  └─────────────┘  └─────────────┘  └───────────────┘  │
└─────────────────────────────────────────────────────────┘
```

### 4.2 数据流设计

```
┌─────────────────────────────────────────────────────────────┐
│                      TUI 界面层                            │
│  DiaryApp.on_input_submit() → 显示消息                     │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                    会话管理层                               │
│  SessionManager.add_message() → 维护对话历史                │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                   Prompt 引导层                             │
│  PromptEngine.build_messages() → 构建设system + history    │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                     LLM 池层                                │
│  LlmPool.chat() → 遍历Provider → 故障转移                  │
│  (支持火山方舟/DeepSeek/OpenAI/Ollama任意兼容API)           │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                     存储层                                  │
│  SQLiteStorage (实时) + TxtArchiver (归档)                 │
└─────────────────────────────────────────────────────────────┘
```

---

## 5. 核心模块详细设计

### 5.1 LLM池层 (`src/llm/`)

```python
# src/llm/pool.py - LLM池核心
class LlmPool:
    """支持故障转移的LLM连接池"""

    def __init__(self, storage):
        self.storage = storage

    async def chat(self, messages: list[dict], **options) -> str:
        providers = await self.storage.get_active_providers()
        for provider in providers:
            try:
                return await self._call_provider(provider, messages, **options)
            except Exception as e:
                await self._handle_error(provider, e)
                continue
        raise Exception("所有Provider均失败")

    async def stream_chat(self, messages: list[dict], **options) -> AsyncIterator[str]:
        providers = await self.storage.get_active_providers()
        for provider in providers:
            try:
                async for chunk in self._stream_provider(provider, messages, **options):
                    yield chunk
                return
            except Exception as e:
                await self._handle_error(provider, e)
                continue
```

### 5.2 会话管理层 (`src/session/`)

```python
# src/session/manager.py
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List
import uuid

@dataclass
class DiarySession:
    """日记会话"""
    id: str
    created_at: datetime
    messages: List[dict] = field(default_factory=list)
    summary: Optional[str] = None
    summary_edited: bool = False  # 总结是否经过手动编辑
    status: str = "active"
    tags: List[str] = field(default_factory=list)  # 标签列表
```

### 5.3 标签系统 (`src/tags/`)

```python
# src/tags/manager.py
from typing import List, Optional

class TagManager:
    """标签管理器"""

    def __init__(self, storage):
        self.storage = storage

    async def add_tag(self, session_id: str, tag: str):
        """为会话添加标签"""
        session = self.storage.get_session(session_id)
        if tag not in session.tags:
            session.tags.append(tag)
            self.storage.update_session(session)

    async def remove_tag(self, session_id: str, tag: str):
        """移除标签"""
        session = self.storage.get_session(session_id)
        if tag in session.tags:
            session.tags.remove(tag)
            self.storage.update_session(session)

    async def list_all_tags(self) -> List[str]:
        """列出所有标签"""
        return self.storage.get_all_tags()

    async def get_sessions_by_tag(self, tag: str) -> List[dict]:
        """按标签查询会话"""
        return self.storage.get_sessions_by_tag(tag)
```

### 5.4 归档与编辑流程 (`src/archive/`)

```python
# src/archive/manager.py

class ArchiveManager:
    """归档管理器 - 支持手动编辑"""

    def __init__(self, llm_pool, storage, txt_archiver):
        self.llm_pool = llm_pool
        self.storage = storage
        self.txt_archiver = txt_archiver

    async def archive_session(self, session_id: str, allow_edit: bool = True) -> dict:
        """
        归档会话
        - 如果 allow_edit=True，生成总结后询问用户是否编辑
        - 如果用户选择编辑，进入编辑模式
        - 用户确认后导出txt
        """
        session = self.storage.get_session(session_id)

        # 1. 调用LLM生成自动总结
        summary = await self._generate_summary(session.messages)

        if allow_edit:
            # 2. 询问用户是否编辑
            edited_summary = await self._prompt_user_edit(summary)
            if edited_summary is not None:
                session.summary = edited_summary
                session.summary_edited = True
            else:
                session.summary = summary
        else:
            session.summary = summary

        # 3. 更新状态并导出txt
        session.status = "archived"
        self.storage.update_session(session)
        self.txt_archiver.export_session(session)

        return {"summary": session.summary, "file_path": ...}

    async def _generate_summary(self, messages: list[dict]) -> str:
        """调用LLM生成总结"""
        # 构建总结用的prompt，保留完整对话记录
        all_messages = "\n".join([
            f"{'用户' if m['role'] == 'user' else 'AI'}: {m['content']}"
            for m in messages if m.get("content")
        ])
        prompt = f"""请为这段日记生成一个简洁的总结，包括：
1. 今天的主要事件
2. 用户的情绪变化
3. 重要的收获或感悟
不超过100字。

日记内容：
{all_messages}"""

        response = await self.llm_pool.chat([
            {"role": "user", "content": prompt}
        ])
        return response

    async def _prompt_user_edit(self, summary: str) -> Optional[str]:
        """
        提示用户是否编辑总结
        返回值：None（用户选择不编辑）/ 编辑后的内容
        """
        # 在TUI中显示总结，并询问
        # "这是AI生成的总结：\n{summary}\n\n是否需要手动编辑？[Y/N]"
        pass
```

### 5.5 Prompt引导引擎 (`src/prompt/`)

```python
# src/prompt/engine.py
class PromptEngine:
    """AI引导Prompt引擎"""

    def __init__(self, prompts_dir: str = "prompts"):
        self.prompts_dir = Path(prompts_dir)
        self.prompts = self._load_prompts()

    def _load_prompts(self) -> dict:
        default_prompt = {
            "system": "你是一个温暖的朋友，擅长通过提问帮助用户记录日记。请用友好的语气，主动引导用户分享今天的经历、感受和想法。每次对话后，根据用户的回答提出一个深入的追问。",
            "archive": "请为这段日记生成一个简洁的总结，包括：1）今天的主要事件；2）用户的情绪变化；3）重要的收获或感悟。不超过100字。"
        }
        return default_prompt
```

### 5.6 存储层 (`src/storage/`)

```python
# src/storage/sqlite.py
class SQLiteStorage:
    """SQLite存储 - 包含sessions和providers表"""

    def __init__(self, db_path: str = "diary.db"):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)

        # sessions表
        conn.execute("""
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

        # LLM providers表
        conn.execute("""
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

        # 标签表
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tags (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                color TEXT
            )
        """)

        conn.commit()
        conn.close()
```

---

## 6. 数据结构

### 6.1 数据库Schema

```sql
-- sessions 表
CREATE TABLE sessions (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    messages TEXT NOT NULL,
    summary TEXT,
    summary_edited INTEGER DEFAULT 0,
    status TEXT DEFAULT 'active',
    tags TEXT DEFAULT '[]'
);

CREATE INDEX idx_sessions_created ON sessions(created_at);
CREATE INDEX idx_sessions_status ON sessions(status);

-- llm_providers 表
CREATE TABLE llm_providers (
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
);

CREATE INDEX idx_providers_active_priority ON llm_providers(is_active, priority);

-- tags 表
CREATE TABLE tags (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    color TEXT
);
```

### 6.2 配置文件格式

```json
// config.json
{
  "llm": {
    "default_model": "gpt-4o-mini",
    "temperature": 0.7,
    "max_tokens": 2048
  },
  "storage": {
    "db_path": "diary.db",
    "diary_dir": "diary"
  },
  "prompts": {
    "custom": true,
    "file": "prompts/prompts.json"
  },
  "ui": {
    "theme": "nord",
    "show_timestamp": true
  },
  "archive": {
    "prompt_edit": true  // 归档时是否提示用户编辑总结
  }
}
```

---

## 7. 目录结构

```
ai-diary/
├── main.py                    # 入口，CLI命令
├── config.json                # 主配置
├── requirements.txt           # 依赖（锁定版本）
├── prompts/
│   └── prompts.json          # 可配置的引导prompt
├── src/
│   ├── __init__.py
│   ├── llm/
│   │   ├── __init__.py
│   │   ├── pool.py            # LLM池核心
│   │   ├── provider.py        # Provider数据模型
│   │   └── error_handler.py   # 错误类型判断
│   ├── session/
│   │   ├── __init__.py
│   │   └── manager.py         # 会话管理
│   ├── tags/
│   │   ├── __init__.py
│   │   └── manager.py         # 标签管理
│   ├── archive/
│   │   ├── __init__.py
│   │   └── manager.py         # 归档管理（含编辑）
│   ├── prompt/
│   │   ├── __init__.py
│   │   └── engine.py          # Prompt引导引擎
│   ├── storage/
│   │   ├── __init__.py
│   │   ├── sqlite.py          # SQLite操作
│   │   └── txt.py             # txt归档
│   └── ui/
│       ├── __init__.py
│       ├── app.py             # TUI主应用
│       ├── screens.py         # 多个界面（历史/编辑等）
│       └── widgets.py         # 自定义组件
├── diary/                     # 归档txt
│   ├── 2026-05-20.txt
│   └── ...
└── diary.db                   # SQLite数据库
```

### 7.1 依赖版本锁定

```text
# requirements.txt - Python依赖（锁定版本）
textual==8.1.0
httpx==0.27.0
openai==1.12.0
python-dotenv==1.0.1
aiosqlite==0.20.0
```

**版本说明：**
- `textual>=8.0`：异步TUI框架
- `httpx>=0.27`：异步HTTP客户端，支持流式
- `openai>=1.12`：OpenAI SDK（兼容火山方舟等OpenAI兼容API）
- `python-dotenv>=1.0`：环境变量管理
- `aiosqlite>=0.20`：异步SQLite支持

---

## 8. 关键实现要点

| 模块 | 关键点 | 注意事项 |
|------|--------|----------|
| LLM池 | 基于参考设计，支持任意OpenAI兼容API | 火山方舟/DeepSeek需适配base_url |
| 故障转移 | 遍历Provider列表，失败自动切换 | 需要正确分类错误类型 |
| 配额管理 | quota_remaining为NULL表示无限制 | 用尽后自动禁用 |
| 标签系统 | JSON存储在sessions表中 | 支持多标签 |
| 手动编辑 | 归档时可选是否编辑 | summary_edited标记是否手动编辑 |
| 异步处理 | Textual基于asyncio | LLM调用必须是async |

---

## 9. 用户使用流程（更新版）

### 启动与配置

1. 首次运行提示配置LLM Provider
2. 添加Provider（火山方舟/DeepSeek/OpenAI等）
3. 设置优先级
4. 保存到SQLite

### 对话流程

1. 启动应用 → 创建新会话
2. AI主动问候：「今天过得怎么样？」
3. 用户输入 → AI回应 → 持续对话

### 归档流程

1. 用户按 `Ctrl+S` 触发归档
2. AI生成自动总结
3. **询问用户**：「是否需要手动编辑总结？」
   - Y：进入编辑模式，用户修改后确认
   - N：直接使用AI生成的总结
4. 导出到 `diary/YYYY-MM-DD.txt`
5. 更新SQLite状态

### 标签操作

1. 会话中可添加标签：`/tag 工作`
2. 查看历史时可按标签筛选
3. 支持创建自定义标签

---

## 10. 相关项目参考

| 项目 | 特点 | 借鉴点 |
|------|------|--------|
| [simonw/llm](https://github.com/simonw/llm) | CLI工具，多LLM支持 | LLM抽象层、多Provider |
| [local-diary-llm](https://github.com/akazukin0570/local-diary-llm) | 本地LLM日记，PyQt6 | Prompt可配置、本地隐私 |
| [~/downloads/web_compressed](~/downloads/web_compressed) | **LLM池设计** | 故障转移、配额管理、错误处理 |

---

## 11. 目标系统设计

### 11.1 功能概述

独立目标库，支持：
- **年度目标**：年度计划、长期愿景
- **月度目标**：月度计划、短期目标
- **习惯养成**：每日/每周重复习惯
- **OKR**：Objective + Key Results

### 11.2 数据模型

```python
# src/goals/models.py
from dataclasses import dataclass, field
from typing import Optional, List
from datetime import date, datetime

@dataclass
class Goal:
    id: str
    title: str                      # 目标名称
    description: str                # 目标描述
    goal_type: str                 # "yearly" / "monthly" / "habit" / "okr"
    target_date: Optional[date]    # 目标日期（习惯类可为NULL）
    progress: int                  # 进度 0-100
    key_results: List[dict]         # KR列表，仅OKR使用
    status: str                     # "active" / "completed" / "archived"
    created_at: datetime
    updated_at: datetime

@dataclass
class KeyResult:
    id: str
    goal_id: str
    title: str                      # KR标题
    target_value: int              # 目标值
    current_value: int             # 当前值
    unit: str                      # 单位，如"次"、"小时"
```

### 11.3 表结构

```sql
-- goals 表
CREATE TABLE goals (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT,
    goal_type TEXT NOT NULL,       -- yearly/monthly/habit/okr
    target_date TEXT,
    progress INTEGER DEFAULT 0,
    key_results TEXT,              -- JSON数组
    status TEXT DEFAULT 'active',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX idx_goals_type ON goals(goal_type);
CREATE INDEX idx_goals_status ON goals(status);

-- key_results 表
CREATE TABLE key_results (
    id TEXT PRIMARY KEY,
    goal_id TEXT NOT NULL,
    title TEXT NOT NULL,
    target_value INTEGER DEFAULT 0,
    current_value INTEGER DEFAULT 0,
    unit TEXT DEFAULT '',
    FOREIGN KEY (goal_id) REFERENCES goals(id)
);
```

### 11.4 功能设计

```python
# src/goals/manager.py
class GoalManager:
    """目标管理器"""

    def __init__(self, storage):
        self.storage = storage

    async def create_goal(self, title: str, goal_type: str, 
                         description: str = "", target_date: date = None) -> Goal:
        """创建目标"""

    async def update_progress(self, goal_id: str, progress: int):
        """更新进度"""

    async def add_key_result(self, goal_id: str, title: str, 
                            target_value: int, unit: str = ""):
        """添加关键结果（OKR用）"""

    async def list_goals(self, goal_type: str = None, status: str = None) -> List[Goal]:
        """列出目标"""

    async def get_active_goals_for_ai(self) -> List[dict]:
        """获取活跃目标，供AI在对话中引用"""
        # 格式化为AI可理解的文本
```

### 11.5 AI集成

> **Provider支持说明**：Function Calling需要LLM原生支持
> - ✅ 支持：火山方舟、DeepSeek、OpenAI、OpenRouter、硅基流动
> - ❌ 不支持：Ollama（本地运行不支持function calling）

```python
# AI Function Calling
functions = [
    {
        "name": "add_goal",
        "description": "添加一个目标（年度/月度/习惯/OKR）",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "目标名称"},
                "description": {"type": "string", "description": "目标描述"},
                "goal_type": {
                    "type": "string", 
                    "enum": ["yearly", "monthly", "habit", "okr"]
                },
                "target_date": {"type": "string", "description": "目标日期 YYYY-MM-DD"}
            },
            "required": ["title", "goal_type"]
        }
    },
    {
        "name": "update_goal_progress",
        "description": "更新目标进度",
        "parameters": {
            "type": "object",
            "properties": {
                "goal_id": {"type": "string"},
                "progress": {"type": "integer", "minimum": 0, "maximum": 100}
            },
            "required": ["goal_id", "progress"]
        }
    }
]

# AI对话示例
用户: "我想今年读50本书"

AI: "很好的目标！要我帮你设置一个"读50本书"的年度目标吗？
    如果设置的话，我会记录你的阅读进度，定期询问你读了多少~"

用户: "好呀"

AI (调用add_goal):
    title: "读50本书"
    goal_type: "yearly"
    description: "2026年阅读50本书"
    target_date: "2026-12-31"

AI: "目标已创建！今年年末我们来验收成果 📚"
```

---

## 12. 倒数日系统设计

### 12.1 功能概述

- **AI自动发现**：在对话中检测用户提到的日期，自动询问是否添加
- **智能提醒**：临近时在日记中提醒
- **事后回访**：结束后询问用户感受

### 12.2 数据模型

```python
# src/countdown/models.py
from dataclasses import dataclass
from typing import Optional, List
from datetime import date, datetime

@dataclass
class Countdown:
    id: str
    title: str                    # 事件标题
    target_date: date            # 目标日期
    reminder_days: List[int]      # 提醒天数，如 [7, 3, 1]
    auto_created: bool           # 是否由AI自动创建
    source_session: str          # 来源会话ID
    status: str                  # "upcoming" / "passed" / "reminded"
    feedback: Optional[str]       # 事后用户反馈
    created_at: datetime
```

### 12.3 表结构

```sql
-- countdowns 表
CREATE TABLE countdowns (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    target_date TEXT NOT NULL,
    reminder_days TEXT,           -- JSON: [7, 3, 1]
    auto_created INTEGER DEFAULT 0,
    source_session TEXT,
    status TEXT DEFAULT 'upcoming',
    feedback TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX idx_countdowns_date ON countdowns(target_date);
CREATE INDEX idx_countdowns_status ON countdowns(status);
```

### 12.4 AI集成设计

> **Provider支持说明**：Function Calling需要LLM原生支持
> - ✅ 支持：火山方舟、DeepSeek、OpenAI、OpenRouter、硅基流动
> - ❌ 不支持：Ollama

```python
# AI Function Calling - 倒数日
functions = [
    {
        "name": "add_countdown",
        "description": "添加一个倒数日提醒",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "事件标题"},
                "target_date": {"type": "string", "description": "目标日期 YYYY-MM-DD"},
                "reminder_days": {
                    "type": "array", 
                    "items": {"type": "integer"},
                    "description": "提前提醒天数，如[7,3,1]表示提前7/3/1天提醒"
                }
            },
            "required": ["title", "target_date"]
        }
    },
    {
        "name": "update_countdown",
        "description": "更新倒数日（如修改日期）",
        "parameters": {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "title": {"type": "string"},
                "target_date": {"type": "string"}
            },
            "required": ["id"]
        }
    },
    {
        "name": "delete_countdown",
        "description": "删除倒数日",
        "parameters": {
            "type": "object",
            "properties": {
                "id": {"type": "string"}
            },
            "required": ["id"]
        }
    }
]

# 用户偏好设置
class UserPreferences:
    """用户偏好 - 控制AI行为"""
    ai_auto_detect_dates: bool = True      # AI是否自动检测日期
    ai_ask_before_add: bool = True          # 检测到日期后是否询问确认
    default_reminder_days: List[int] = [7, 3, 1]  # 默认提醒天数
```

### 12.5 对话流程示例

```
场景1: 用户提到日期
─────────────────────
用户: "下周三是我的生日！"

AI: "哇，那太棒了！🎂
    要不要我帮你设置一个倒数日提醒？
    这样等到那天我可以提前祝你生日快乐，也可以问问你打算怎么庆祝~"

用户: "好呀"

AI (调用add_countdown):
    title: "我的生日"
    target_date: "2026-05-27"
    reminder_days: [7, 3, 1]

AI: "已经设置好啦！到时候我会提醒你的 💫"


场景2: 日记时提醒
────────────────────
AI: "你好！今天过得怎么样？有什么想分享的吗？

    对了，提醒一下：你的生日还有 7 天哦！"


场景3: 事后回访
────────────────────
AI: "你好！今天过得怎么样？

    对了，之前你的生日那天过得怎么样？有什么感想吗？"
```

### 12.6 提醒检查逻辑

```python
# src/countdown/reminder.py
class ReminderChecker:
    """倒数日提醒检查"""

    def __init__(self, storage):
        self.storage = storage

    async def check_reminders(self) -> List[dict]:
        """检查需要提醒的倒数日"""
        today = date.today()
        countdowns = self.storage.get_upcoming_countdowns()

        reminders = []
        for cd in countdowns:
            days_left = (cd.target_date - today).days
            if days_left in cd.reminder_days:
                reminders.append({
                    "countdown": cd,
                    "days_left": days_left,
                    "message": f"还有 {days_left} 天：{cd.title}"
                })

        # 检查已过期的，倒数日后回访
        passed = self.storage.get_recently_passed_countdowns(days=7)
        for cd in passed:
            reminders.append({
                "countdown": cd,
                "is_feedback": True,
                "message": f"回顾：{cd.title}那天过得怎么样？"
            })

        return reminders
```

---

## 13. TUI界面设计 - 侧边栏

### 13.1 布局结构

```
┌────────────────┬──────────────────────────────────────────┐
│   AI 日记 ✍️   │                                          │
├────────────────┼──────────────────────────────────────────┤
│                │                                          │
│  📅 倒数日     │    你今天过得怎么样？                     │
│  ─────────     │    有什么想分享的吗？                    │
│  春节 45天     │                                          │
│  ⭐ 生日 7天   │    ─────────────────────────────────     │
│                │                                          │
│  🎯 目标       │    [你]: 今天工作挺忙的...               │
│  ─────────     │                                          │
│  📚 读50本书   │    [AI]: 听起来充实！                   │
│     进度 15%   │          后来呢？                         │
│  🏃 健身       │                                          │
│     已15天 ↑   │                                          │
│                │                                          │
├────────────────┼──────────────────────────────────────────┤
│ > 输入...      │    [发送]                                │
└────────────────┴──────────────────────────────────────────┘
      侧边栏                    主聊天区
```

### 13.2 侧边栏组件

```python
# src/ui/sidebar.py
from textual.widgets import Static
from textual.containers import Container

class Sidebar(Container):
    """侧边栏 - 显示倒数日和目标"""

    def __init__(self, countdown_manager, goal_manager):
        super().__init__()
        self.countdown_manager = countdown_manager
        self.goal_manager = goal_manager

    async def render(self) -> ComposeResult:
        yield Static("📅 倒数日", id="section-title")
        # 动态渲染倒数日列表

        yield Static("🎯 目标", id="section-title")
        # 动态渲染目标列表
```

### 13.3 快捷操作

| 操作 | 说明 |
|------|------|
| `/goal` | 快速添加目标 |
| `/countdown` | 快速添加倒数日 |
| `/goals` | 查看所有目标 |
| `/cd` | 查看所有倒数日 |

---

## 14. 数据库完整Schema

```sql
-- sessions 表
CREATE TABLE sessions (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    messages TEXT NOT NULL,
    summary TEXT,
    summary_edited INTEGER DEFAULT 0,
    status TEXT DEFAULT 'active',
    tags TEXT DEFAULT '[]'
);

CREATE INDEX idx_sessions_created ON sessions(created_at);
CREATE INDEX idx_sessions_status ON sessions(status);

-- llm_providers 表
CREATE TABLE llm_providers (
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
);

CREATE INDEX idx_providers_active_priority ON llm_providers(is_active, priority);

-- tags 表
CREATE TABLE tags (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    color TEXT
);

-- goals 表
CREATE TABLE goals (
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
);

CREATE INDEX idx_goals_type ON goals(goal_type);
CREATE INDEX idx_goals_status ON goals(status);

-- key_results 表
CREATE TABLE key_results (
    id TEXT PRIMARY KEY,
    goal_id TEXT NOT NULL,
    title TEXT NOT NULL,
    target_value INTEGER DEFAULT 0,
    current_value INTEGER DEFAULT 0,
    unit TEXT DEFAULT '',
    FOREIGN KEY (goal_id) REFERENCES goals(id)
);

-- countdowns 表
CREATE TABLE countdowns (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    target_date TEXT NOT NULL,
    reminder_days TEXT,
    auto_created INTEGER DEFAULT 0,
    source_session TEXT,
    status TEXT DEFAULT 'upcoming',
    feedback TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX idx_countdowns_date ON countdowns(target_date);
CREATE INDEX idx_countdowns_status ON countdowns(status);

-- user_preferences 表
CREATE TABLE user_preferences (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
```

---

## 15. 目录结构（更新）

```
ai-diary/
├── main.py                    # 入口，CLI命令
├── config.json                # 主配置
├── requirements.txt           # 依赖
├── prompts/
│   └── prompts.json          # 可配置的引导prompt
├── src/
│   ├── __init__.py
│   ├── llm/
│   │   ├── __init__.py
│   │   ├── pool.py            # LLM池核心
│   │   ├── provider.py        # Provider数据模型
│   │   └── error_handler.py   # 错误类型判断
│   ├── session/
│   │   ├── __init__.py
│   │   └── manager.py         # 会话管理
│   ├── tags/
│   │   ├── __init__.py
│   │   └── manager.py         # 标签管理
│   ├── goals/
│   │   ├── __init__.py
│   │   ├── models.py          # 目标数据模型
│   │   ├── manager.py         # 目标管理
│   │   └── kr_manager.py      # 关键结果管理
│   ├── countdown/
│   │   ├── __init__.py
│   │   ├── models.py          # 倒数日数据模型
│   │   ├── manager.py         # 倒数日管理
│   │   └── reminder.py       # 提醒检查逻辑
│   ├── archive/
│   │   ├── __init__.py
│   │   └── manager.py         # 归档管理（含编辑）
│   ├── prompt/
│   │   ├── __init__.py
│   │   └── engine.py          # Prompt引导引擎
│   ├── storage/
│   │   ├── __init__.py
│   │   ├── sqlite.py          # SQLite操作
│   │   └── txt.py             # txt归档
│   └── ui/
│       ├── __init__.py
│       ├── app.py             # TUI主应用
│       ├── sidebar.py         # 侧边栏组件
│       ├── screens.py         # 多个界面（历史/编辑等）
│       └── widgets.py         # 自定义组件
├── diary/                     # 归档txt
│   ├── 2026-05-20.txt
│   └── ...
└── diary.db                   # SQLite数据库
```

---

## 16. 关键实现要点（更新）

| 模块 | 关键点 | 注意事项 |
|------|--------|----------|
| LLM池 | 基于参考设计，支持任意OpenAI兼容API | 火山方舟/DeepSeek需适配base_url |
| 故障转移 | 遍历Provider列表，失败自动切换 | 需要正确分类错误类型 |
| 配额管理 | quota_remaining为NULL表示无限制 | 用尽后自动禁用 |
| 标签系统 | JSON存储在sessions表中 | 支持多标签 |
| 手动编辑 | 归档时可选是否编辑 | summary_edited标记 |
| 目标系统 | 独立目标库，支持OKR | AI可引用目标信息 |
| 倒数日 | AI自动发现+事后回访 | 需配置用户偏好 |
| 异步处理 | Textual基于asyncio | LLM调用必须是async |

---

## 17. 用户使用流程（完整版）

### 启动与配置

1. 首次运行提示配置LLM Provider
2. 添加Provider（火山方舟/DeepSeek/OpenAI等）
3. 设置优先级
4. 保存到SQLite
5. 配置AI偏好（自动检测日期/询问确认）

### 对话流程

1. 启动应用 → 创建新会话
2. AI检查倒数日提醒 → 问候中自然提醒
3. AI主动问候：「今天过得怎么样？」
4. 用户输入 → AI回应 → 持续对话
5. **AI自动检测**：对话中提到日期时询问是否添加

### 归档流程

1. 用户按 `Ctrl+S` 触发归档
2. AI生成自动总结
3. **询问用户**：「是否需要手动编辑总结？」
   - Y：进入编辑模式，用户修改后确认
   - N：直接使用AI生成的总结
4. 导出到 `diary/YYYY-MM-DD.txt`
5. 更新SQLite状态

### 目标管理

- 使用 `/goal` 快速添加目标
- AI在对话中可引用目标进度
- 支持OKR关键结果追踪

### 倒数日

- AI自动检测用户提到的日期
- 询问确认后自动添加
- 临近时日记中提醒
- 事后回访用户感受

---

## 18. 里程碑与时间规划

### 18.1 开发阶段划分

| 阶段 | 周期 | 主要交付物 | 关键里程碑 |
|------|------|------------|------------|
| **Phase 1: 基础框架** | 1周 | LLM池核心、存储层、TUI基础框架 | 可运行"你好"对话 |
| **Phase 2: 核心功能** | 1.5周 | 对话引导、归档流程、标签系统 | 完成完整日记流程 |
| **Phase 3: 扩展功能** | 1周 | 目标系统、倒数日系统 | 侧边栏正常显示 |
| **Phase 4: 完善与测试** | 0.5周 | Bug修复、体验优化、文档 | 首版发布 |

> 总工期：**约4周**（预估每天投入1-2小时）

### 18.2 里程碑定义

| 里程碑 | 验收标准 |
|--------|----------|
| M1: 可运行基础 | LLM池可调用，UI可启动，显示AI回复 |
| M2: 完整对话 | 完成"提问→回答→归档"全流程，归档txt正常生成 |
| M3: 侧边栏可用 | 倒数日和目标在侧边栏正确显示 |
| M4: 首版可用 | 主要功能可用，无阻塞性bug |

---

## 19. 风险评估与应对

### 19.1 技术风险

| 风险 | 影响 | 概率 | 应对措施 |
|------|------|------|----------|
| LLM API 不稳定 | 对话中断 | 中 | LLM池故障转移自动切换 |
| 配额耗尽 | 无法使用 | 中 | 配额管理 + 多Provider备用 |
| Provider API变更 | 需适配 | 低 | 基于OpenAI兼容接口，变更影响小 |
| SQLite数据损坏 | 数据丢失 | 低 | txt归档作为备份，定期备份db文件 |

### 19.2 实现风险

| 风险 | 影响 | 概率 | 应对措施 |
|------|------|------|----------|
| TUI复杂度超出预期 | 进度延迟 | 中 | 预留buffer，优先核心功能 |
| Function Calling不支持 | 目标/倒数日功能降级 | 低 | 手动模式作为fallback |
| 多Provider配置复杂 | 用户配置困难 | 中 | 提供默认配置模板，简化配置流程 |

### 19.3 风险监控

- 每周检查一次进度与里程碑偏差
- 每次对话记录Provider错误日志，便于后续优化

---

## 20. 质量标准与验收条件

### 20.1 功能验收

| 功能 | 验收条件 |
|------|----------|
| LLM池 | 可添加/编辑/删除Provider；故障转移生效；配额检查生效 |
| 对话引导 | AI主动问候并持续引导；可正常对话 |
| 归档 | Ctrl+S触发归档；自动总结生成；可手动编辑；txt文件正确生成 |
| 标签 | 可添加/删除标签；可按标签筛选历史 |
| 目标系统 | 可创建年度/月度/习惯/OKR目标；AI可引用目标信息 |
| 倒数日 | AI可自动检测日期；提醒正确触发；事后回访生效 |
| 侧边栏 | 倒数日、目标正确显示；数据实时更新 |

### 20.2 非功能要求

| 要求 | 标准 |
|------|------|
| 启动时间 | < 3秒 |
| AI响应时间 | < 10秒（网络正常情况下） |
| 数据安全 | 本地存储，无网络明文传输密码 |
| 兼容性 | Python 3.10+；macOS/Linux/Windows |

### 20.3 发布标准

- M4里程碑达成
- 核心流程可跑通
- 无数据丢失风险
- 基本的错误提示到位

---

## 21. 相关项目参考

| 项目 | 特点 | 借鉴点 |
|------|------|--------|
| [simonw/llm](https://github.com/simonw/llm) | CLI工具，多LLM支持 | LLM抽象层、多Provider |
| [local-diary-llm](https://github.com/akazukin0570/local-diary-llm) | 本地LLM日记，PyQt6 | Prompt可配置、本地隐私 |
| [~/downloads/web_compressed](~/downloads/web_compressed) | **LLM池设计** | 故障转移、配额管理、错误处理 |

---

## 22. 待确认问题（最终版）

**已确认功能**：
1. ✅ LLM池：支持自定义接口（火山方舟、DeepSeek等）
2. ✅ 标签分类
3. ✅ 手动编辑总结
4. ✅ 目标系统（年度/月度/习惯/OKR）
5. ✅ 倒数日（AI自动发现+提醒+事后回访）
6. ✅ 侧边栏显示
7. ✅ 无需密码保护

**无待确认问题，需求已对齐完成。**