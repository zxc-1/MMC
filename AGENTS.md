# AGENTS.md — MMC 仓库协作与交付规范

所有在本仓库工作的 AI Agent 与自动化工具必须严格遵守以下规范。以下红线优先级高于任何默认习惯或自动推进策略。

## 1. Git、PR 与发版红线（强制执行）

1. **严禁直推 `master` 分支**
   - 任何源码、UI、字体资源、测试或文档修改，**必须**从最新 `origin/master` 切出独立分支（如 `feat/<topic>`、`fix/<topic>`、`chore/<topic>`、`docs/<topic>`）。
   - 严禁在 `master` 分支直接提交，严禁执行 `git push origin master`、`git push origin HEAD:master` 或任何强制推送（`--force` / `--force-with-lease` 到 `master`）。
2. **所有变更必须走 Pull Request**
   - 修改并完成验证后，将特性分支推送至 `origin`，创建指向 `master` 的 Pull Request。
   - PR 描述须写明：变更原因与范围、真实执行的测试命令与结果、未覆盖的实机/原生 Windows 验收项。
3. **严禁擅自合并 PR**
   - 提交或更新 PR 后必须停下等待用户 Review。
   - **未经用户在当前对话轮次明确发出“合并”指令，严禁执行 `gh pr merge` 或调用 GitHub API 合并任何 PR。**
4. **严禁擅自打 Tag 与发布 Release**
   - **未经用户在当前对话轮次明确发出“发版 / 发布 Release / 打 Tag”指令，严禁创建或推送任何 Git Tag（如 `v0.9.*`），严禁执行 `gh release create`、`gh release edit` 或上传 `MMCS.zip` 发行包。**
   - 即使是对刚发布版本的紧急修复，也必须重新走「新建分支 → 提交推送 → 创建 PR → 等待用户审核与发版指令」的完整流程，绝不允许跳过 PR 直接改码重打包发版。

## 2. 工程与业务安全约束

- **技术栈与文件编码**：保持现有 Python 3.12 + PyQt5 + Matplotlib 桌面架构。编辑已有文件时**必须保留原文件的 UTF-8 BOM（`utf-8-sig`）及原有编码格式**；未经用户确认不得新增生产运行时依赖。
- **硬件安全与模拟隔离**：开发、调试和自动化测试期间禁止自动连接真实仪器或改动生产测量数据，统一使用模拟模式、测试夹具与离屏渲染（`QT_QPA_PLATFORM=offscreen`）。必须完整保留已有硬件安全联锁、三轴开环起点人工确认、校准失败拦截、串口读写超时保护与运行期软件停止入口。
- **内置字体与便携包规范**：全平台统一加载 `fonts/ui/` 内置字体（`Frex Sans GB`、`Inter`、`DejaVu Sans Mono`）并维护 `fonts/ui/manifest.json` 与许可证完整性；Windows x64 便携包组装与校验遵循 `documentation/Windows.md`（仅在 PR 合并且用户明确要求发版后组装发行版）。

## 3. 提 PR 前必跑验证

- 关联模块单测先行验证，提交 PR 前在仓库根目录运行全量离屏回归测试并确认全部通过：
  ```bash
  QT_QPA_PLATFORM=offscreen python3 -B -m unittest discover -s tests -p 'test_*.py'
  ```
- 模块职责边界参阅 `documentation/Architecture.md`，配方运行与实验室实机验收标准参阅 `documentation/Recipe-Runs.md`。
