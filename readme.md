# Sakura Agent

Sakura 是一个基于 LangChain Deep Agents 的单用户助手。网页和命令行共用智能体、SQLite 历史、Markdown 笔记与个人偏好。它可以读取网页、委派调研和写作任务、管理会话文件和调用 Bash。

## 启动

在项目根目录使用 Python 3.12 和 Bash。首次安装时执行以下命令，已有虚拟环境可以跳过第一行。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n app/.env.example app/.env
```

在 `app/.env` 填写 `DEEPSEEK_API_KEY`。环境变量优先于文件。聊天默认使用 `deepseek-flash`，可用 `DEEPSEEK_MODEL` 和 `DEEPSEEK_BASE_URL` 覆盖。搜索使用同一密钥请求 DeepSeek 官方搜索服务。

### Web 聊天

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

在浏览器打开 [Sakura](http://127.0.0.1:8000)。回车发送，Shift+回车换行。回复时点击停止按钮取消生成。已开始执行的外部命令不会因停止生成而回滚。用侧栏恢复旧会话、查看笔记或偏好。对话可以重命名和归档，归档保留原始记录，可随时恢复。

服务面向本机单用户，使用单个 Uvicorn worker。审批和活动 Bash 会话保存在该进程中。最多同时生成 4 个会话，单个会话同时只允许一轮。最多缓存 5 个会话的 Bash 进程，回收后仍能恢复工作目录和聊天。执行命令、写文件、修改笔记和偏好都需在页面确认，120 秒无响应视为拒绝。

### FastAPI 和 SSE

[接口文档](http://127.0.0.1:8000/docs) 提供请求结构。所有写请求都要带 `X-Sakura: web` 请求头，浏览器仅允许同源请求。

| 接口 | 用途 |
| --- | --- |
| `GET /api/chats`、`POST /api/chats` | 列表与创建，创建响应中的 id 用于后续路径 |
| `PATCH /api/chats/{id}` | 更新 title 或 archived |
| `GET /api/chats/{id}/messages` | 读取还原后的用户与助手消息 |
| `POST /api/chats/{id}/stream` | 发送 `{"message":"你好"}`，接收 text/event-stream |
| `POST /api/chats/{id}/approvals/{key}` | 发送 `{"allow":true}` 或 `{"allow":false}`，每个审批仅生效一次 |
| `GET /api/memory`、`GET /api/notes`、`GET /api/notes/{title}` | 偏好、笔记列表与分页正文 |

`app/web.py` 生成 SSE 事件。浏览器通过 POST 和 fetch 读取流，按空行分帧。start 表示开始，delta 携带增量文本，approval 请求确认，resolved 关闭对应确认，done 携带渲染后的 Markdown，error 返回可展示的错误。等待期间每 10 秒发送心跳注释。

### Docker 可选启动

配置 `app/.env` 后运行 `docker compose up --build`。仅映射本机 8000 端口，数据库和工作区保存在独立命名卷里。容器内 Bash 操作容器文件系统。要沿用桌面项目的历史，请直接使用上面的本地启动方式。

### 命令行

```bash
python -m app.agents.langchain_
```

默认接续 `chat-001`。用 `python -m app.agents.langchain_ --thread study` 开始或恢复另一段聊天。输入 `exit`、`quit` 或按 Ctrl+D 退出。

## 会话和偏好

| 命令 | 用法 |
| --- | --- |
| `/help`、`/threads` | 查看帮助或列出所有会话，星号标出当前会话 |
| `/new study` | 新建并切换会话，省略名称时自动生成。名称可用字母、数字、短横线、下划线 |
| `/switch chat-001`、`/history` | 切换到已有会话，查看当前会话最近 20 条用户和助手消息 |
| `/remember 风格 先给结论，再举例` | 写入同一个本地用户的长期偏好，所有会话的下一次模型调用生效 |
| `/memory`、`/forget 风格` | 查看或移除偏好。删除偏好不会清除曾经提到过它的对话 |
| `/model`、`/model deepseek-flash` | 查看或切换当前进程中的模型，同时更新子智能体 |

直接输入的偏好命令立即执行。用自然语言要求助手记住或忘记时，终端会展示拟写入的内容并请求确认。请勿把密码或令牌当作偏好保存。

## 第五阶段计划与使用方式

目标是让用户自己维护助手的工作方式，能够检查草稿、验证效果并恢复旧版。

| 步骤 | 范围 | 验收方式 |
| --- | --- | --- |
| 5.1 已实现 | 技能管理与格式检查 | 新建、编辑、Markdown 预览，检查当前草稿或全部已保存技能。错误内容无法写入 |
| 5.2 已实现 | 全局指令与即时加载 | 修改角色、语言或工作约定后，在原会话下一轮即可看到新配置 |
| 5.3 已实现 | 编辑保护 | 离开前提示未保存修改，检测磁盘版本冲突，保留一份可恢复的上一版 |
| 5.4 后续建议 | 技能试运行 | 给每项技能准备触发与不触发的示例，隔离文件写入，展示实际读取的技能和工具调用 |
| 5.5 后续建议 | 版本与评估 | 保存多版变更、对比差异，使用固定样例比较技能触发率与任务结果 |

### 技能管理

从网页侧栏打开「技能管理」，选中现有技能或点击「新建技能」。新建时填写目录名，例如 `meeting-notes`。编辑器会自动填写对应的 name。示例文件如下。

```markdown
---
name: meeting-notes
description: 用户提供会议记录并要求提取决议、负责人和截止日期时使用。
---

先概括会议结论，再按任务、负责人和截止日期列出行动项。缺少的信息标为待确认。
```

「检查技能」验证当前草稿的 YAML、重名字段、名称、目录匹配、描述和正文。「检查全部技能」重新扫描磁盘文件，列出需要修正的项目。检查不会调用模型或执行技能，无法判断模型是否会在特定任务中选用该技能。预览只展示 Markdown 正文。

### 全局指令

「全局指令」直接编辑助手使用的 `app/resources/AGENTS.md`。可以修改身份、语言和回答风格。技能位于 `app/resources/skills/<目录名>/SKILL.md`。模型的文件工具对这些资源仍只有读取权限，原有 Bash 和写入确认继续有效。

按 Cmd+S 或 Ctrl+S 保存。网页生成回复期间需等待本轮结束。保存后新旧会话都在下一轮重新加载，无需清空数据库或重启进程。单文件上限为 128 KiB。「载入上一版」将最近备份读入草稿，再次保存才会覆盖磁盘文件。备份保存在 `data/config-history/`。Docker Compose 用独立的 sakura-resources 卷保存容器配置。

## 从资料到笔记

1. 输入 `/new study`，然后说“让研究助手检索 Deep Agents 的 Skills 用法，读取官方网页核对，给出链接”。
2. 说“让写作助手把结论整理成学习笔记，保存为 Deep Agents 入门”。确认后会生成 `data/notes/Deep Agents 入门.md`。
3. 切换到其他会话，说“查找标题包含入门的笔记，读给我听”。笔记支持按标题或正文检索、新建、追加、替换和删除。
4. 只想留在当前会话时，可以说“把草稿保存到 /workspace/draft.md”。文件工具支持列目录、查找、检索内容、读取、新建、修改和删除。对文件和笔记的写入及删除需要确认。

## Deep Agents 组件

| 组件 | 在项目中的用途 |
| --- | --- |
| `CompositeBackend` | 将虚拟路径 `/workspace/` 映射到 `data/workspaces/<会话名>/`，将 `/resources/` 映射到只读的 `app/resources/`。其余路径用于会话内部状态 |
| `app/resources/AGENTS.md` | 设置角色、来源核对、偏好和工具使用规则 |
| `app/resources/skills/` | 按需加载 `web-research`、`markdown-notes` 和 `drafting` 的操作步骤 |
| `task` | 主智能体可委派给 `researcher`、`writer` 和通用只读助手。子智能体不能直接写工作区、修改笔记或运行 Bash |
| `web_search`、`fetch_url` | 通过 DeepSeek 搜索和[读取公开网页](https://api-docs.deepseek.com/api/fetch/)。完整链接会发送给服务，长正文每次读取 12000 字符 |
| SQLite | 自动识别原来的会话，按会话保存消息及 Shell 目录，在所有会话间共享偏好 |

## Shell 持久化

[ShellToolMiddleware](https://reference.langchain.com/python/langchain/agents/middleware/shell_tool/ShellToolMiddleware) 管理 Bash 进程。每次执行前终端会显示目录和命令，输入 `y` 才执行。直接回车会拒绝，非交互输入也会拒绝。命令以当前用户权限在本机执行，工作目录不限制文件访问。输出会发给模型并随聊天保存。单条命令超时 30 秒，输出上限为 100 行和 16 KiB。

| 内容 | 保存范围 |
| --- | --- |
| 对话和工具结果 | SQLite 检查点按会话名保存，重启后自动恢复 |
| 文件 | 默认位于 `data/workspaces/<会话名>/`，退出后保留 |
| 当前目录 | 每次 Shell 调用后保存相对路径。重启时若目录已删除或在工作区外，回到该会话根目录 |
| 环境变量、函数 | 同一个 Bash 进程跨轮保留，切换会话、退出、超时或重启 Bash 后清空 |

可以用一个新会话验证。请助手在工作区创建并进入 `demo`，写入一个文本文件。确认执行后退出，再用相同的 `--thread` 启动，请它运行 `pwd` 并读取文件。

## 代码和验证

- `app/agents/langchain_.py` 负责命令行、异步模型切换和流式输出。
- `app/agents/shell.py` 负责终端确认、复用 Bash 和释放资源。
- `app/agents/data/memory_sqlite.py` 在 `data/agent_memory.db` 管理聊天检查点、偏好和会话目录。
- `app/agents/tools/markdown_tools.py`、`preferences.py` 提供共享笔记与长期偏好工具。变更确认由 `app/agents/approval.py` 处理。
- `app/agents/tools/deepseek_search.py` 与 `app/client/httpclient.py` 负责搜索工具和 HTTP 请求。

运行 `python -m unittest discover -s tests -v`。测试使用模拟模型、真实 Bash 和临时 SQLite 数据库，无需 API 密钥。
