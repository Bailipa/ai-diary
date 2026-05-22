# AI Diary 重构计划

> 最后更新：2026-05-22 | 版本 0.1.2-dev | Phase 1-3 全部完成

---

## 目录

1. [项目健康评估](#1-项目健康评估)
2. [架构诊断](#2-架构诊断)
3. [Bug 清单](#3-bug-清单)
4. [优化清单](#4-优化清单)
5. [重构路线图](#5-重构路线图)
6. [架构目标](#6-架构目标)
7. [Phase 3 实施审计](#7-phase-3-实施审计)

---

## 1. 项目健康评估

### 概览

| 维度 | 状态 | 说明 |
|------|:---:|------|
| P0 阻塞级 Bug | ✅ 全部清除 | 输入框卡顿、429 误禁、重复归档、历史不可见 |
| P1 高优 Bug/优化 | ✅ 全部完成 | 会话恢复、Provider 重启用、编辑、自动归档、上下文注入、日志、搜索、类型解析 |
| P2 体验改善 | ✅ 全部完成 | 侧边栏、搜索过滤、统计、Provider 向导、流式对话 |
| P3 代码整洁 | ✅ 全部完成 | 命令注册表、Service 层分离、executor 已删除、工具调用架构 |
| 测试覆盖 | ✅ 89 个测试 | 7 个测试文件、命令层 / Registry / Pool / Context / 工具调用集成全量覆盖 |
| 日志系统 | ✅ 已建立 | `logging.getLogger("ai_diary")`，输出到 `~/.ai-diary/diary.log` |
| 架构解耦 | ✅ 完成 | app.py 562 行 (TUI 渲染+事件)；命令注册表 (commands/)；服务层 (services/)；LLM 池 + 工具调用 |

### 功能清单

所有核心功能已实现：

- **对话引导**：三层追问框架，系统 prompt 可配置
- **LLM 池**：多 Provider 故障转移 + 配额管理
- **标签系统**：JSON 存储，支持多标签
- **手动编辑**：`/edit delete N / retry N / N "新内容"`
- **自动归档**：启动时检测日期间隔，自动归档昨日/多日前活跃会话
- **上下文注入**：分级注入 (Mem0 记忆 + 近期摘要 + 活跃目标 + 倒数日) + 使用策略指引
- **Token 截断**：保留最近 40 条消息 (约 20 轮)
- **搜索过滤**：FTS5 全文搜索，支持 `-t` 标签、`--from`/`--to` 日期
- **目标系统**：yearly / monthly / habit / okr + 进度追踪
- **倒数日系统**：AI 自动发现日期、临近提醒、事后回访
- **Mem0 记忆**：语义检索、跨会话回忆
- **工具调用架构**：OpenAI compatible function calling, `chat_with_tool_loop()`, 确认机制
- **流式对话**：无 tools 时 `stream_chat()` 逐字渲染

### 进度统计

```
P0 ■■■■■ 5/5 清除
P1 ■■■■■ 11/11 完成
P2 ■■■■■ 8/8 完成
P3 ■■■■■ 8/8 完成
─────────────────
Phase 1-3 ■■■■■ 全部完成
测试       89 passed
```

---

## 2. 架构诊断

### 2.1 当前架构

```
┌─ TUI 层 (app.py ~562 行) ────── 仅渲染和事件绑定
│  ├── 对话渲染 ── Static widget 挂载
│  ├── 命令分发 ── 委托给 CommandRegistry.execute()
│  ├── 工具调用循环 ── _chat_with_tools() → LlmPool.chat_with_tool_loop()
│  ├── 确认机制 ── ConfirmationRequired 异常 → y/n 用户输入
│  └── 流式渲染 ── stream_chat() 逐字更新 widget
│
├─ 命令层 (src/commands/) ──────── 一处定义，自动 help + 用户/AI 复用
│  ├── base.py ── Command(tool_schema, requires_confirmation)
│  ├── registry.py ── 注册、解析、get_tool_schemas()、execute_tool()
│  ├── goals.py ── GoalAddCommand + GoalsListCommand
│  ├── countdowns.py ── CountdownAddCommand + CountdownsListCommand
│  ├── tags.py ── TagCommand
│  ├── session.py ── HistoryCommand + ArchiveCommand
│  ├── search.py ── SearchCommand (FTS5)
│  ├── edit.py ── EditCommand
│  ├── memory.py ── MemoryCommand
│  ├── doctor.py ── DoctorCommand
│  └── ...
│
├─ 服务层 (src/services/) ──────── 纯逻辑，无 UI 依赖，独立可测
│  ├── session.py ── SessionService
│  ├── archive.py ── ArchiveService
│  ├── context.py ── ContextService (整合 goals/countdowns/summaries/memories)
│  ├── provider.py ── ProviderService
│  ├── doctor.py ── DoctorService
│  └── memory.py ── MemoryService (Mem0 封装)
│
├─ LLM 层 (src/llm/) ──────────── 工具调用 + 故障转移
│  ├── pool.py ── LlmPool (chat / stream_chat / chat_with_tool_loop)
│  ├── provider.py ── LlmProvider 数据模型
│  └── error_handler.py ── 错误类型判断 + 自动禁用 quota 耗尽 Provider
│
├─ 引擎层 (src/prompt/) ───────── 系统 prompt + 上下文注入策略
│  └── engine.py ── PromptEngine (build_messages / get_system_prompt)
│
├─ 存储层 (src/storage/) ──────── SQLite + txt 归档
│  ├── sqlite.py ── SQLiteStorage (sessions / goals / countdowns / providers / tags / FTS5)
│  └── txt.py ── TxtArchiver
│
├─ 领域层 ──────────────────────── 独立管理器
│  ├── src/goals/manager.py
│  ├── src/countdown/manager.py
│  ├── src/tags/manager.py
│  ├── src/session/manager.py
│  └── src/archive/manager.py
```

### 2.2 解决的核心矛盾

**原问题**：每增加一个 `/命令` 需修改 3 处 (`_handle_command` + `/help` 字符串 + `_auto_execute_commands`)

**现状**：一处注册 (`CommandRegistry.register()`)，自动生成：
- `/help` 文本 — `registry.help_text()`
- 用户输入分发 — `registry.execute()`
- AI 工具调用 — `registry.get_tool_schemas()` + `registry.execute_tool()`

### 2.3 工具调用架构

Phase 3 完成的核心升级：从文本命令解析 → OpenAI tool calling

```
Phase 2 (旧): 用户输入 → LLM → AI 回复（含 "/goal add 学Rust" 文本行）
                           → _auto_execute_commands() regex 挖 /command
                           → execute_from_ai() 解析字符串参数

Phase 3 (新): 用户输入 → LLM（带 tools 参数）→ AI 返回 tool_calls JSON
           → chat_with_tool_loop() 自动执行工具
           → 结果回传 LLM → LLM 生成自然语言回复
```

**已清理的死代码：**
- `execute_from_ai()` — 5 个命令的文本解析方法
- `execute_all_from_ai()` / `extract_command_line()` — regex 解析
- `_auto_execute_commands()` — app.py 方法
- `safe_for_ai` 标记 — 8 个文件
- `src/services/executor.py` — 整文件删除

**确认机制**：写入工具 (`add_goal`, `add_countdown`) 标记 `requires_confirmation=True`，TUI 层抛 `ConfirmationRequired` → 弹 `[确认执行? y/n]` → 用户下一条输入即为确认。

---

## 3. Bug 清单

### 3.1 已修复

| # | Bug | 文件 | 修复内容 |
|---|-----|------|---------|
| 1 | `mkdir` 缺 `parents=True` | `storage/txt.py:13` | 改为 `mkdir(parents=True, exist_ok=True)` |
| 2 | 归档总标记 `summary_edited=True` | `archive/manager.py:22` | 直接设 `summary_edited=False` |
| 3 | `_with_retry` else 分支不可达 | `llm/pool.py:36-50` | 重构为 `last_error = None` + 循环末 `raise last_error` |
| 4 | 429 永久禁用 Provider | `error_handler.py` + `sqlite.py` | 拆分 402=quota, 429=rate_limit |
| 5 | Ctrl+S 重复归档 | `ui/app.py:854` | `_archiving` 锁 |
| 6 | `not_found` 关键词过宽 | `error_handler.py:24` | 从列表中移除 |
| 7 | Provider 无法重新启用 | `sqlite.py` + `app.py` | `/provider enable <name>` |
| 8 | 输入框提交后卡住 | `ui/app.py:234` | `event.input.value = ""` 移至 await 前 |
| 9 | 空会话堆积 | `sqlite.py` + `app.py` | `abandon_empty_sessions()` |
| 10 | 幽灵测试数据 | DB 清理 | 删除残留会话 + txt |

### 3.2 待修复

无已知 bug。

---

## 4. 优化清单

### 4.1 已完成

| # | 优化 | 类型 | 说明 |
|---|------|------|------|
| 1 | Token 截断 | 功能 | `prompt/engine.py:96-103`, MAX_HISTORY_MESSAGES=40, 超出裁剪 |
| 2 | DB 连接复用 | 低优 | SQLite 单用户场景，每请求新建连接开销可忽略 |
| 3 | `LlmProvider` dead code | 整洁 | dataclass 保留供类型标注；`_get_provider_attr()` 兼容 dict 访问 |
| 4 | 会话恢复 | 功能 | 上次对话消息重新挂载到 chat widget |
| 5 | `/goal add` 支持类型 | 功能 | `_parse_goal_title()` 解析 yearly/monthly/habit/okr，类型标签显示 |
| 6 | 流式重试 | 功能 | `_with_retry()` 指数退避 + `_stream_provider` 独立错误处理 |
| 7 | `base_url` 重复 strip | 整洁 | ProviderService 解析时处理 |
| 8 | 日志系统 | 功能 | `logging.getLogger("ai_diary")`, 输出到 `~/.ai-diary/diary.log` |
| 9 | `.gitignore` | 工程 | 忽略 .venv/ diary.db config.json |
| 10 | 侧边栏全表查询 | 性能 | 30 秒 interval 更新，单次最多 5 goals + 3 countdowns |
| 11 | 首次使用体验 | 功能 | 无 Provider 时显示引导信息 |
| 12 | `/history` 历史浏览 | 功能 | 日期列表 + 指定日期查看完整对话 + 摘要 |
| 13 | AI 记忆 | 功能 | Mem0 语义检索 + 每轮对话后自动 remember |
| 14 | 侧边栏信息密度 | 功能 | 日期、统计、倒数日、目标 |
| 15 | 归档后翻阅 | 功能 | `/summaries` 浏览摘要；`/summary YYYY-MM-DD` 修改摘要 |
| 16 | 搜索过滤 | 功能 | FTS5 全文搜索 + `-t` 标签 + `--from`/`--to` 日期 |
| 17 | 统计洞察 | 功能 | 本月天数 + 最近日期显示在侧边栏 |
| 18 | Provider 配置向导 | 功能 | kv/pipe 格式输入引导 |
| 19 | 提示词设计 | 功能 | System prompt 重构：三层追问框架 + 去拟人化 + 工具使用说明 |
| 20 | 核心原则 | 架构 | 去拟人化、三层追问框架落实 |
| 21 | 工具调用架构 | 架构 | `chat_with_tool_loop()` + `ConfirmationRequired` + command tool_schema |
| 22 | 文本编辑 | 功能 | `/edit delete N / retry N / N "新内容"` |
| 23 | 自动归档 | 功能 | 启动时检测日期间隔，自动归档 + 通知 |
| 24 | 上下文注入重构 | 功能 | ContextService 分级注入 + 使用策略指引 |
| 25 | 流式对话接入 UI | 功能 | 无 tools 时 `stream_chat()` 逐字渲染 |
| 26 | 记忆系统 (Mem0) | 功能 | `MemoryService` remember/recall，每轮对话 + 归档自动提取 |

---

## 5. 重构路线图

### Phase 1: 止血 —— 架构解耦基础 ✅ 完成

| 步骤 | 产出 | 状态 |
|------|------|:---:|
| 1.1 命令注册表 | `src/commands/` (registry.py + base.py + 16 命令模块) | ✅ |
| 1.2 操作层剥离 | `src/services/` (session/archive/context/provider/doctor/memory) | ✅ |
| 1.3 Doctor 命令 | `/doctor` 全量健康检查 | ✅ |

### Phase 2: 回血 —— 核心体验补齐 ✅ 完成

| 步骤 | 产出 | 状态 |
|------|------|:---:|
| 2.1 文本编辑 | `/edit delete N / retry N / N "新内容"` | ✅ |
| 2.2 自动归档 | 启动时检测日期间隔，自动归档 + 通知 | ✅ |
| 2.3 记忆系统 | Mem0 封装 (remember/recall)，每轮对话 + 归档自动提取 | ✅ |
| 2.4 上下文注入重构 | ContextService 分级注入 + 使用策略指引 | ✅ |
| 2.5 Token 截断 | MAX_HISTORY_MESSAGES=40，超出裁剪 | ✅ |
| 2.6 日志系统 | `logging.getLogger("ai_diary")` 全项目 | ✅ |
| 2.7 搜索过滤 | FTS5 全文搜索 + `-t` / `--from` / `--to` 过滤 | ✅ |
| 2.8 `/goal add` 类型 | yearly/monthly/habit/okr 类型解析 + 标签显示 | ✅ |

### Phase 3: 造血 —— 工具调用 + 测试 ✅ 完成

| 步骤 | 产出 | 状态 |
|------|------|:---:|
| 3.1 命令注册表落地 | CommandRegistry 统一用户/AI 命令路径 | ✅ |
| 3.2 工具调用架构 | `chat_with_tool_loop()` + `ConfirmationRequired` + `Command.tool_schema` | ✅ |
| 3.3 测试基础设施 | 89 个测试，7 个测试文件，命令层/Registry/Pool/Context/工具调用集成 | ✅ |

### Phase 4: 待定

Phase 1-3 已完成所有计划功能。Phase 4 方向（按需选择）：

| 方向 | 说明 |
|------|------|
| 流式工具调用 | 当前工具调用用非流式，流式 + tool_calls 解析可实现更好的 UX |
| Provider 图形化配置 | 替换 kv/pipe 格式输入为 TUI 表单 |
| 数据统计分析 | 日记频率热力图、情绪趋势、目标完成率 |
| 导出备份 | JSON/PDF 导出，自动备份到云存储 |
| 多语言支持 | i18n prompt 设计 |

---

## 6. 架构目标

### 完成后的架构

```
┌──────────────────────────────────────────┐
│ TUI (app.py ~562 行)                      │
│ 只做: 渲染、事件绑定、UI 状态              │
│ 命令分发 → CommandRegistry                 │
│ LLM 调用 → _chat_with_tools()             │
│ 确认机制 → ConfirmationRequired            │
│ CSS: diary.tcss (独立文件)                 │
├──────────────────────────────────────────┤
│ Command Registry (src/commands/)          │
│ 一处定义 → user /execute + AI tool_schema │
│ 16 个命令模块, 4 个声明 tool_schema        │
├──────────────────────────────────────────┤
│ Context Engine (src/services/context.py)  │
│ 整合 Mem0 记忆 + 目标 + 倒数日，分级注入   │
├──────────────────────────────────────────┤
│ Memory Layer (src/services/memory.py)     │
│ Mem0 封装: remember / recall              │
├──────────────────────────────────────────┤
│ Service Layer (src/services/)             │
│ Session, Archive, Goal, Countdown,        │
│ Provider, Doctor, Memory, Context         │
│ 纯函数/类，无 UI 依赖，可独立测试          │
├──────────────────────────────────────────┤
│ LLM Pool (src/llm/)                      │
│ chat / stream_chat / chat_with_tool_loop  │
│ 故障转移 + 工具调用                        │
├──────────────────────────────────────────┤
│ Storage / Mem0 / Config                   │
│ SQLite + FTS5 + 中文分词                   │
└──────────────────────────────────────────┘
```

### 各层职责边界

| 层 | 拥有什么 | 不拥有什么 |
|----|---------|-----------|
| TUI | Textual widget、事件路由、通知、确认弹窗 | 业务逻辑、命令执行、数据库操作 |
| Command Registry | 命令定义、参数校验、帮助生成、tool_schema 生成 | UI 渲染、LLM 调用 |
| Context Engine | 记忆检索调度、上下文拼接、注入优先级 | prompt 文本内容 |
| Memory Layer | Mem0 CRUD、语义搜索 | UI、对话管理 |
| Service | 纯逻辑、状态转换、数据验证 | UI、Textual 依赖 |

### 重构原则回顾

1. ✅ **始终向前兼容** — 每次变更后 App 仍可正常启动使用
2. ✅ **先抽离再改造** — 先建 service 层包装现有逻辑，再优化内部实现
3. ✅ **TUI 不减功能** — 重构期间不丢任何现有功能
4. ✅ **每个 Phase 一次性提交** — Phase 1-3 各为独立交付
5. ✅ **CLI Creator 思维** — 每个操作都是可组合的独立单元，TUI 只是消费者

---

## 7. Phase 3 实施审计

### 7.1 变更统计

| 维度 | Phase 2 末 | Phase 3 末 |
|------|----------|----------|
| 测试用例 | 19 | **89** |
| 测试文件 | 2 | **7** |
| 测试代码 | ~230 行 | **1,175 行** |
| app.py | ~480 行 | 562 行 |
| `safe_for_ai` 声明 | 8 个文件 | **全部移除** |
| `execute_from_ai()` 方法 | 5 个命令 | **全部移除** |
| `execute_all_from_ai()` / `extract_command_line()` | registry.py | **移除** |
| `src/services/executor.py` | 59 行 | **文件删除** |

### 7.2 工具调用架构对比

```
Phase 2 (文本命令解析):
  用户输入 → LLM chat(messages) 
          → AI 回复含文本 "/goal add 学Rust"
          → _auto_execute_commands() regex 挖行
          → execute_all_from_ai() 逐个 execute_from_ai()
          → execute_from_ai() 解析字符串参数

Phase 3 (OpenAI tool calling):
  用户输入 → LLM chat_with_tool_loop(messages, tools=tool_schemas)
          → LLM 返回 tool_calls: [{function: {name: "add_goal", arguments: {...}}}]
          → tool_handler() 检查 requires_confirmation
          → registry.execute_tool() 执行结构化参数
          → 结果回传 LLM → LLM 生成自然语言回复
```

### 7.3 新增/变更文件

| 文件 | 类型 | 说明 |
|------|:---:|------|
| `src/commands/base.py` | 改 | +`tool_schema`, +`requires_confirmation`, +`execute_tool()`, -`safe_for_ai`, -`execute_from_ai()` |
| `src/commands/registry.py` | 改 | +`get_tool_schemas()`, +`execute_tool()`, +`_find_by_tool_name()`, -`execute_from_ai()`, -`execute_all_from_ai()`, -`extract_command_line()` |
| `src/commands/goals.py` | 改 | +`tool_schema`(add_goal), +`execute_tool()`, -`safe_for_ai`, -`execute_from_ai()` |
| `src/commands/countdowns.py` | 改 | +`tool_schema`(add_countdown), +`execute_tool()`, -`safe_for_ai`, -`execute_from_ai()` |
| `src/commands/tags.py` | 改 | +`tool_schema`(add_tag), +`execute_tool()`, -`safe_for_ai`, -`execute_from_ai()` |
| `src/commands/session.py` | 改 | +`tool_schema`(view_history), +`execute_tool()`, -`safe_for_ai`, -`execute_from_ai()` |
| `src/commands/search.py` | 改 | -`safe_for_ai` |
| `src/commands/edit.py` | 改 | -`safe_for_ai` |
| `src/commands/doctor.py` | 改 | -`safe_for_ai` |
| `src/commands/summaries.py` | 改 | -`safe_for_ai` |
| `src/commands/providers.py` | 改 | -`safe_for_ai` |
| `src/commands/memory.py` | 改 | -`safe_for_ai` |
| `src/commands/help.py` | 改 | -`safe_for_ai` |
| `src/llm/pool.py` | 改 | +`_do_call_provider_raw()`, +`chat_with_tool_loop()`, +`_chat_with_tool_loop_single()`, +`ConfirmationRequired` |
| `src/prompt/engine.py` | 改 | 移除文本命令格式指令，替换为工具使用说明 |
| `src/ui/app.py` | 改 | +`_chat_with_tools()`, +`_streaming_chat()`, +`_handle_confirmation()`, +`_describe_tool()`, -`_auto_execute_commands()` |
| `src/services/__init__.py` | 改 | -`CommandExecutor` 导出 |
| `src/services/executor.py` | 删 | 文本命令解析被工具调用架构替代 |
| `tests/conftest.py` | 改 | +`full_registry`, +`mock_llm_pool()`, +`make_command_context()` |
| `tests/test_commands.py` | 新 | 31 个命令层测试 |
| `tests/test_registry.py` | 新 | 17 个 Registry 测试 |
| `tests/test_pool.py` | 新 | 6 个 LlmPool 测试 |
| `tests/test_context.py` | 新 | 9 个 ContextService 测试 |
| `tests/test_tool_calling.py` | 新 | 6 个端到端工具调用测试 |
| `tests/test_services_new.py` | 改 | 替换 TestCommandExecutor → TestRegistryTools (10 用例) |
| `tests/fixtures/__init__.py` | 新 | fixtures 包初始化 |

---

## 附录: 文件清理记录

| 旧文件 | 处理 | 原因 |
|--------|------|------|
| `BUGS.md` | 合并后删除 | 内容归入本文 §3 |
| `OPTIMIZATIONS.md` | 合并后删除 | 内容归入本文 §4 |
| `PLAN.md` | 合并后删除 | 内容归入本文 §5, §6 |
| `src/services/executor.py` | Phase 3 删除 | 文本命令解析被工具调用架构替代 |
