# AI Opportunity Radar — Agent Engineering Guide

本项目（AI 机会雷达）是由多 Agent 协同驱动的 AI 新技术分层洞察、沙箱真机验证与分层机会市场系统，采用 `openSDD` (V5) 实施严格规格驱动开发（Spec-Driven Development）。

## 工程目录概览
- `SDD/00-constitution/`：项目演进宪章
- `SDD/01-specs/`：产品、数据、API、UI 及各 `features/FD-*/spec.md` 权威规格（受 `openSDD` 追踪）
- `SDD/02-plans/`：特性测试设计计划
- `.sdd/`：`openSDD` 配置（`config.json`）与任务证据清单（`tasks/*.json`）
- `vendor/openSDD/`：`openSDD` V5 框架子模块
- `backend/`：FastAPI 服务端、多源信号采集器、Agent 1/2/3（技术洞察 / 变现评估 / 沙箱实验探针）、机会市场状态机与多通道推送
- `frontend/`：移动端优先 PWA 应用（同时兼容 FastAPI 全栈在线模式与 GitHub Pages 静态离线模式）
- `tests/`：绑定 AC 标识的 Pytest 自动化验收测试套件

## SDD 标准开发闭环命令
```bash
node .sdd/framework/runtime/cli.mjs prepare --project . --task FD-XXX
node .sdd/framework/runtime/cli.mjs bind --project . --task FD-XXX --host codex --session <SESSION_ID>
node .sdd/framework/runtime/cli.mjs verify --project . --task FD-XXX
node .sdd/framework/runtime/cli.mjs validate --project .
node .sdd/framework/runtime/cli.mjs close --project . --task FD-XXX
```

<!-- opensdd:begin -->
Read .sdd/config.json, then read rules/core.md under its frameworkDir before development. Follow docs/runtime.md for task evidence/session binding and docs/hosts.md for the selected host. Read-only investigation is allowed before specification preparation.
<!-- opensdd:end -->
