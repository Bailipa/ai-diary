# AI Diary 架构设计

> 最后更新：2026-05-23 | 版本 0.1.2-dev

## 架构总览

```
┌─ TUI 层 (ui/app.py ~856 行) ──────── 渲染和事件绑定
│  ├── 对话渲染 ── Markdown + Static widget
│  ├── 命令分发 ── 委托给 CommandRegistry
│  ├── 工具调用 ── stream_chat_with_tool_loop()
│  ├── 确认机制 ── ConfirmationRequired → y/n 输入
│  └── 侧边栏 ── 日期、统计、倒数日、目标、时间表
│
├─ 命令层 (commands/) ──────────────── 一处注册，用户/AI 复用
│  ├── base.py ── Command(tool_schema, requires_confirmation) + CommandResult
│  ├── registry.py ── 注册、解析、get_tool_schemas()、execute_tool()
│  └── goals/countdowns/tags/... ── 各命令实现
│
├─ 服务层 (services/) ──────────────── 纯逻辑，无 UI 依赖，独立可测
│  ├── session.py ── 会话生命周期 + get_or_create
│  ├── archive.py ── LLM 总结 + txt 导出
│  ├── context.py ── 上下文注入（目标/倒数日/摘要/记忆/时间表）
│  ├── provider.py ── LLM Provider CRUD + 连通性测试
│  ├── doctor.py ── 健康检查（DB/配置/Provider/Prompts）
│  ├── memory.py ── Mem0 封装（语义记忆）
│  ├── search.py ── Tavily 网页搜索
│  ├── goal.py ── 目标 CRUD + 进度追踪
│  ├── countdown.py ── 倒数日 CRUD + 提醒检查
│  └── tag.py ── 标签 CRUD
│
├─ LLM 层 (llm/) ───────────────────── 多 Provider 故障转移
│  ├── pool.py ── chat / stream_chat / stream_chat_with_tool_loop
│  ├── provider.py ── LlmProvider 数据模型
│  └── error_handler.py ── 错误分类 + 自动禁用
│
├─ 提示词层 (prompt/) ──────────────── 系统提示词 + 上下文注入
│  └── engine.py ── 多文件拼装 + build_messages / build_context_block
│
├─ 存储层 (storage/) ───────────────── SQLite + FTS5 + txt 归档
│  ├── sqlite.py ── 8 表 + FTS5 全文搜索 + 中文分词
│  └── txt.py ── 日期命名的 txt 文件导出
│
├─ 时间表 (time_schedule/) ─────────── 当日活动记录
│  └── __init__.py ── CRUD + 侧边栏格式化
│
└─ 配置 (config.py) ────────────────── ~/.ai-diary/ 统一路径
```

## 目录结构

```
ai-diary/
├── main.py                 # 入口
├── pyproject.toml          # 依赖 + pytest 配置
├── prompts/                # 可配置的引导提示词 (*.md)
├── src/
│   ├── ui/                 # Textual TUI
│   │   ├── app.py          # 主应用 (~856 行)
│   │   ├── widgets.py      # HistoryInput 组件
│   │   └── diary.tcss      # CSS 样式
│   ├── commands/           # 命令注册表
│   ├── services/           # 服务层（全部业务逻辑）
│   ├── llm/                # LLM 池 + 工具调用
│   ├── prompt/             # 提示词引擎
│   ├── storage/            # SQLite + txt
│   ├── time_schedule/      # 时间表
│   └── config.py           # 配置路径
├── tests/                  # 154 个测试用例
└── docs/                   # 文档
```

## 核心设计决策

### 工具调用架构（Phase 3 完成）

从文本正则解析升级为 OpenAI compatible function calling：

```
用户输入 → LLM（带 tools 参数）→ tool_calls JSON
→ tool_handler() 检查确认 → registry.execute_tool()
→ 结果回传 LLM → 自然语言回复
```

写入工具（add_goal, add_countdown）需用户确认。确认机制通过 `ConfirmationRequired` 异常实现，TUI 层弹出 `[确认执行? y/n]` 提示。

### 上下文注入

`ContextService.build()` 分级收集：
1. Mem0 语义检索记忆（top_k=3）
2. 近期会话摘要（limit=3）
3. 活跃目标（limit=5） + 倒数日（limit=3）
4. 今日时间表

注入策略（build_context_block）明确指示 LLM 如何使用各类上下文，而非简单堆砌数据。

### 命令注册表

每个命令一次性注册，自动生成：
- `/help` 文本
- 用户输入分发
- AI tool calling schema
- 工具执行路由

新增命令无需修改 UI 层。

### LLM 池故障转移

遍历活跃 Provider 列表（按优先级排序），逐个尝试调用。失败自动切换下一位。错误分三类处理：
- **quota 错误**（402 / insufficient_quota）：自动禁用该 Provider
- **rate_limit**（429）：指数退避重试
- **connection**：跳过继续尝试

### 提示词设计原则

- **去拟人化**：不伪装"朋友"，明确是 AI 程序
- **三层追问框架**：自由书写 → 话题跳跃 → 自然收束
- **禁止行为**：不主动建议、不情绪化回应
- **模板分离**：identity / dialogue / scheduling / forbidden / tools / closing / archive 各司其职

## 数据存储

### SQLite（8 表）
- `sessions` — 对话历史（JSON 字段）
- `llm_providers` — API 配置
- `tags` — 标签库
- `goals` / `key_results` — 目标系统
- `countdowns` — 倒数日
- `timeslots` — 时间表
- `sessions_fts` — FTS5 全文索引
- `user_preferences` — 用户偏好

### txt 归档
`~/.ai-diary/diary/YYYY-MM-DD.txt` — 每次归档的可读备份

## 测试策略

154 个测试，7 个测试文件：
- `test_app.py` — app.py 纯逻辑（41）
- `test_commands.py` — 命令层（31）
- `test_prompts.py` — 提示词完整性（17）
- `test_registry.py` — 命令注册表（10）
- `test_context.py` — 上下文注入（9）
- `test_services_new.py` — Provider/工具调用（9）
- `test_services.py` — 集成测试（10）
- `test_tool_calling.py` — 端到端工具调用（6）
- `test_pool.py` — LLM 池（13）

## 各层职责边界

| 层 | 拥有什么 | 不拥有什么 |
|----|---------|-----------|
| TUI | Textual widget、事件路由、确认弹窗 | 业务逻辑、命令执行、DB 操作 |
| Command Registry | 命令定义、参数校验、tool_schema | UI 渲染、LLM 调用 |
| Context Engine | 记忆检索调度、上下文拼接 | prompt 文本内容 |
| Memory Layer | Mem0 CRUD | UI、对话管理 |
| Service | 纯逻辑、状态转换、数据验证 | UI、Textual 依赖 |
| Storage | CRUD、迁移、FTS5 | 业务规则、格式化 |
