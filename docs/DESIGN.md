# ctxforge 设计说明

ctxforge 把项目配置和角色配置组合成提示词，再启动 Claude Code 或 Codex。文件选择由用户控制，AI CLI 按提示读取现有文件。安装和命令示例见 [README](../README.md)。

## 配置与状态

| 位置 | 内容与生命周期 |
| --- | --- |
| `.ctxforge/project.toml` | 项目名、说明、检测到的 CLI、默认语言、工具注册表和 MemPalace 设置。当前格式为 v2。 |
| `.ctxforge/profiles/<name>/profile.toml` | 角色、CLI、工作记录、关键文件、注入顺序、预算和工具排除项。当前格式为 v7。 |
| 角色目录下的 `journal.md`、`pitfalls.md`、`usermemo.md` | 前两项记录进度和经验。用户备忘由用户维护，只有收到明确要求才可修改。 |
| 角色目录下的 `.session`、`sessions.json` | 当前会话 ID，以及包含工作目录、修改时间和预览的本地索引。原始对话由对应 CLI 保存。 |
| `.claude/commands/ctx-*.md` | Claude 命令模板，随当前角色重新生成。 |
| `.claude/settings.local.json` | 启用 MemPalace 时，由 ctxforge 管理的 Claude 钩子和用户自己的设置共存。 |
| `~/.ctxforge/credentials/` | 系统级凭证快照和 `manifest.json`。可用 `CTXFORGE_HOME` 更改父目录。 |

配置字段和默认值以 [schema.py](../src/ctxforge/spec/schema.py) 为准。工作记录路径相对于角色目录，关键文件路径相对于项目根目录。写入时保留空的 `key_files.paths` 和显式设为空的工作记录映射。

### 加载与迁移

- `Project.load()` 从起始目录逐级向上查找 `.ctxforge/`。`init [PATH]` 在指定目录创建配置，重复执行时更新检测结果和语言，保留现有项目设置。
- `run`、`ctx update` 和 `ctx compress` 在启动 AI 前调用 `ProfileManager.prepare()`，完成版本迁移、补齐关键文件列表并创建缺失的工作记录。查看配置和文件列表时只读。
- v1 角色从旧的 `cli.active` 继承 CLI。交互终端提供 CLI 和自动批准选项。v3 工作记录、v4 工具和 v7 记忆设置由模型补齐。迁移 v4 显式选择的工具时，用项目工具集合减去 `tools.enabled` 得到 `tools.disabled`。v6 为已有工作记录加入用户备忘。
- 使用角色的 `cli.name`，缺失时回退到项目的 `cli.active`。默认关闭自动批准。CLI 检测与 Runner 注册表当前支持 `claude`、`codex`。

## 会话启动与续接

1. 解析角色。显式名称必须存在。省略时自动选中唯一角色，多个角色在终端中交互选择。
2. 验证 CLI，读取当前角色的会话指针和索引。若指针与已有索引冲突，优先采用索引中最近的会话。兼容只有 `.session` 的旧角色。
3. 新会话按 `injection.order` 排列角色、工作记录和关键文件路径。`role_first` 从角色开始，`files_first` 从关键文件开始，默认语言附在末尾。工作记录的优先级始终更高。`injection.greeting` 控制首次问候。
4. Claude 通过 `--append-system-prompt` 接收提示词，新会话使用预先生成的 UUID。Codex 将提示词和问候合并成一个参数，通过本机日志发现真实会话 ID，发现后立即写入角色目录，进程退出后刷新预览。
5. 续接时分别调用 `claude --resume ID` 或 `codex resume ID`，沿用已有上下文，跳过首次问候与提示词注入。续接成功后才更新角色的会话指针。列表每页 20 条，按 `N` 和 `P` 翻页，按回车取消。

### Codex 历史列表

- `L` 按当前角色索引中的 ID 查询最新记录。没有索引时，查询当前工作目录的交互会话。`LA` 允许跨目录选择。选择后保留原会话的工作目录信息。
- 通过 `codex app-server` 的 `thread/list` 按游标取回未归档的 CLI 和编辑器会话。续接使用选中线程的 `id`，同一会话树中的多个线程可以共享 `sessionId`。标题优先显示用户设置的名称，若预览是 ctxforge 注入的启动提示，则尝试读取本地日志中的最近消息。
- 接口不可用时，角色列表回退到本地索引，目录和全局列表回退到 Codex 的 `sessions/` 日志。接口成功返回空列表时直接结束，避免重新显示已归档或删除的记录。

## 上下文维护

`ctx profile` 与 `profile show` 共用展示逻辑。`ctx files` 列出工作记录和关键文件的状态、行数及字符数。`ctx update` 和 `ctx compress` 通过角色对应的 `run_oneshot()` 执行，`--all` 逐个处理角色，遇到失败时返回退出码。

命令行和 Claude 斜杠命令共用 [维护提示](../src/ctxforge/core/maintenance.py)。维护范围是当前角色的工作记录及其列出的项目文件。修改关键文件清单前需征求确认，压缩时保留技术细节和用户注释。Claude 模板额外接收 `$ARGUMENTS`。

## 凭证管理

`cred capture` 将本机登录文件复制到按 CLI 和名称组织的快照目录。`cred list` 和 `cred status` 通过文件指纹识别当前登录。`switch` 在切离已选快照前核对身份，匹配时保存已刷新的登录文件，再恢复目标快照。`cred clean` 清理受管快照，项目的 `clean` 只清理项目状态。

## 实验性集成

`tool` 和 `mempalace` 仍处于稳定性验证阶段，公开使用说明聚焦已支持的常用流程。

- `tool` 支持 Registry 搜索、GitHub 的 `server.json` 和手工注册。项目工具对角色默认可用，按 `tools.disabled` 排除。Claude 启动前检查命令和环境变量，按同一份检查结果生成工具说明与临时 MCP 配置。进程结束时清理临时文件。
- 项目级 `[mempalace]` 控制启用、存储路径、预加载、检查点间隔和压缩前保存。角色级 `[memory]` 保留用于配置兼容。默认路径为 `.ctxforge/memory/mempalace`，命名空间为 `profile/<slug>`，Wing 为 `profile-<slug>`。
- 新会话可预加载当前角色的历史记忆。Claude 通过 MCP 及 `Stop`、可选的 `PreCompact` 钩子保存记忆。Codex Runner 当前支持提示词预加载，MCP 配置传递和自动保存仍待实现。
- `ctxforge mempalace debug [PROFILE]` 可独立检查运行环境、预加载和钩子。`ctxforge run --debug-memory` 显示本次启动的实际注入状态。
