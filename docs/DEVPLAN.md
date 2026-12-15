# ctxforge 开发计划

用户操作见 [README](../README.md)，配置与运行机制见 [设计说明](DESIGN.md)，发布历史见 [CHANGELOG](../CHANGELOG.md)。

## 待办

以下顺序按现有功能的可靠性和日常使用频率排列。

| 优先级 | 工作 | 验收目标 |
| --- | --- | --- |
| 高 | 补齐工具命令测试 | 用本地样例覆盖 Registry 搜索、GitHub 导入、手工注册、安装失败、启停和删除，验证各角色的工具排除项。 |
| 高 | 验证 MemPalace 与会话隔离 | 覆盖多个角色、重命名、不同 CLI 和并发会话，核对预加载、检查点和压缩前保存的目标命名空间。 |
| 高 | 完成 Codex 的记忆集成 | 验证可用的 MCP 配置传递和自动保存方式，确保诊断输出与实际能力一致。 |
| 中 | 改进命令行体验 | 支持临时指定 CLI、查看完整注入提示、删除角色和非交互初始化。 |
| 中 | 增加 Aider Runner | 补齐交互启动、单次执行、错误处理和能力检测。 |
| 后续 | 可选的 AI 辅助初始化 | 接入已有 `llm/` 模块，支持建议角色与关键文件，并保留当前静态扫描流程。 |
| 后续 | 上下文增强与预算控制 | 评估 Git 上下文、依赖分析、语义选取、注入预算和 MCP 服务端模式。 |

## 代码入口

- `bootstrap.py` 和 `console/application.py` 负责启动诊断与命令注册。`console/commands/` 编排用户操作。
- `analysis/` 负责静态扫描，`spec/` 负责 TOML 加载与模型校验，`storage/` 负责配置、会话索引和 Claude 文件的读写。
- `core/` 负责项目、角色、迁移、提示组装、凭证及实验性集成。`runner/` 负责调用外部 CLI 和读取其会话日志。
- `llm/` 封装可选 SDK 和 CLI 回退。常规启动使用本地 CLI。

## 本地验证

在 Python 3.10 或更高版本的虚拟环境中，从仓库根目录执行

```bash
python -m pip install -e '.[dev]'
python -m pytest -q
ruff check src tests
mypy src
```

使用 Poetry 开发时，依赖变化后同步 `poetry.lock`，并用 `poetry check --lock` 检查一致性。构建使用 Hatchling，PyPI 页面内容来自 [PYPI.md](PYPI.md)。

发布时同步 `pyproject.toml` 的两个版本字段和 `src/ctxforge/__version__.py`，更新变更日志，在 GitHub Releases 和 PyPI 发布相同版本。
