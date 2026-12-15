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

## 内建多轮红蓝对抗自收敛协议（Multi-Round Adversarial Self-Convergence Protocol）
为彻底杜绝「单轮局部交付、等用户追问才发现下一层 Gap」与「只在本地 FastAPI 测试而忽略线上纯静态 GitHub Pages 实际运行环境」，所有涉及业务闭环或前端看板的迭代在向用户交付前**必须自主循环执行以下红蓝对抗收敛门禁，直至 `gaps == []`**：
1. **真实快照与八维闭环硬审计（禁止仅跑 Mock 单测即停机）**：
   必须运行 `python3 -m backend.cli audit --strict`，对 `frontend/data/` 真实生产快照、六大赛道纯净买单线索覆盖率、`L3_HIGH_VALUE` 旗舰晋升、服务端与静态端六赛道交付对齐、`.zip` 投产包 AST 编译、GitHub Actions 云端工作流及邮箱脱敏执行端到端核验；若存在任何 `gap`，必须当场修复并重新审计，严禁带病交付。
2. **纯静态无后端真机仿真验证（Zero-Backend GitHub Pages Parity）**：
   线上真实载体为 `https://my-ai-test.github.io/AI-opportunity/`（无常驻 FastAPI 进程）+ GitHub Actions。UI 与交互验收必须在**零 `/api/*` 后端的纯静态 HTTP 服务**下完成移动端（`375x812`）实测，确保全部 6 大赛道线索、交付物生成、账本/CRM 云端同步在纯静态模式下 100% 闭环。
3. **多轮自检收敛判据**：
   只有当 `python3 -m backend.cli audit --strict`（`score == 100, gaps == []`）、`python3 -B -m pytest -v`、`node .sdd/framework/runtime/cli.mjs validate --project .` 以及线上 GitHub Actions CI & Pages 部署全部一次性绿灯收敛后，方可结束当前交付回合。

<!-- opensdd:begin -->
Read .sdd/config.json, then read rules/core.md under its frameworkDir before development. Follow docs/runtime.md for task evidence/session binding and docs/hosts.md for the selected host. Read-only investigation is allowed before specification preparation.
<!-- opensdd:end -->
