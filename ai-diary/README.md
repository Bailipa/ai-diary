# AI Diary

本地运行的 AI 日记软件 — 通过与 AI 对话的形式记录日记，自动总结归档。

## 特性

- **对话式日记** — AI 主动提问引导，自然语言记录一天
- **多 LLM Provider** — 支持 OpenAI / DeepSeek / 火山方舟 / Ollama 等任意 OpenAI 兼容 API，自动故障转移
- **日程记录** — AI 自动识别对话中的活动并记录时间表
- **目标追踪** — 年度/月度/习惯/OKR，支持进度更新
- **倒数日** — AI 自动发现日期，临近提醒，事后回访
- **AI 记忆** — Mem0 语义检索，跨会话回忆
- **全文搜索** — FTS5 全文搜索，支持标签和日期过滤
- **双存储** — SQLite 查询 + txt 归档
- **本地隐私** — 所有数据存储在本地，无需密码

## 快速开始

```bash
# 克隆仓库
git clone https://github.com/Bailipa/ai-diary.git
cd ai-diary

# 安装依赖
pip install -e .

# 启动
diary
```

首次启动会引导你配置 LLM Provider。支持任意 OpenAI 兼容 API：

| Provider | base_url | 模型示例 |
|----------|----------|----------|
| OpenAI | `https://api.openai.com/v1` | gpt-4o-mini |
| DeepSeek | `https://api.deepseek.com/v1` | deepseek-chat |
| 火山方舟 | `https://ark.cn-beijing.volces.com/api/v3` | doubao-pro-32k |
| Ollama (本地) | `http://localhost:11434/v1` | qwen2.5 |

## 使用方式

| 操作 | 说明 |
|------|------|
| 直接输入 | 与 AI 对话，记录日记 |
| `/goal add <title>` | 添加目标（支持 yearly/monthly/habit/okr） |
| `/countdown add <title> <date>` | 添加倒数日 |
| `/tag <name>` | 为当前会话添加标签 |
| `/history` | 查看历史日记 |
| `/search <keyword>` | 全文搜索日记 |
| `/time list` | 查看今日时间表 |
| `/summaries` | 浏览所有日记摘要 |
| `/provider list` | 查看已配置的 LLM Provider |
| `/doctor` | 运行健康检查 |
| `/edit delete N` | 删除第 N 条消息及之后内容 |
| `Ctrl+G` | 归档当前会话 |
| `Ctrl+C` | 取消 AI 生成 / 退出 |
| `Ctrl+Q` | 退出 |

## 项目结构

```
ai-diary/
├── main.py              # 入口
├── prompts/             # 可配置的系统提示词
├── src/
│   ├── ui/              # Textual TUI
│   ├── commands/        # 命令注册表
│   ├── services/        # 业务逻辑层
│   ├── llm/             # LLM 池 + 工具调用
│   ├── prompt/          # 提示词引擎
│   ├── storage/         # SQLite + txt 存储
│   ├── time_schedule/   # 时间表管理
│   └── mentor/          # 职业成长知识库
├── tests/               # 154 个测试用例
└── docs/                # 架构文档
```

## 数据存储

所有数据存储在 `~/.ai-diary/` 下：

```
~/.ai-diary/
├── diary.db          # SQLite 数据库
├── diary/            # txt 归档文件
├── config.json       # 运行时配置
├── prompts/          # 引导提示词
└── diary.log         # 运行日志
```

## 架构

```
TUI (app.py) → Command Registry → Services → Storage / Mem0
                              ↕
                         LLM Pool (chat / stream / tool_loop)
```

- **服务层** — 纯逻辑，无 UI 依赖，可独立测试
- **命令注册表** — 一次性注册，统一分发用户命令和 AI 工具调用
- **LLM 池** — 多 Provider 故障转移 + 配额管理
- **上下文注入** — 分级注入（记忆 + 摘要 + 目标 + 倒数日 + 时间表）

## 开发

```bash
# 安装开发依赖
pip install -e ".[dev]"

# 运行测试
pytest

# 运行测试（详细输出）
pytest -v
```

## License

[MIT](LICENSE)
