---
title: "三层配置分离治理（Secrets 密钥 / Variables 可原位追加变量 / 仓库默认配置）与公开产物邮箱脱敏"
type: feature-spec
id: "004"
status: "approved"
priority: "P0"
created: "2026-12-15"
author: "AI Opportunity Team"
depends_on: ["001", "002", "003"]
required_by: []
layer: "A"
mvp: true
release: "v2.1.1"
product_spec_ref: "SDD/01-specs/PRODUCT_SPEC.md v2.0"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# FD-004: 三层配置分离治理与公开产物邮箱脱敏

## 概述

解决此前 GitHub Actions 所有配置均塞入只写加密的 `Repository secrets` 导致非密钥开关（如 `EMAIL_ENABLED`、`LLM_MODEL`）不可见、以及收件人列表（`EMAIL_TO`）每次追加新邮箱时因原值隐藏被迫全量盲写覆盖的痛点；同时消除公开仓库静态报告快照（`frontend/data/latest.json` 及 `reports/*.json`）中 `notification_results` 明文暴露个人收件邮箱的隐私隐患。

**范围边界（Out of Scope）**:
- 不把高敏凭证（API Key、SMTP 授权码、SendKey、Webhook 令牌）移出 `Repository secrets`；不把个人邮箱地址硬编码进公开 Git 代码配置文件。

---

## 用户故事

### US-001: 收件人列表与运行开关的可视化查看及原位追加
作为 **通过 GitHub Actions 定期接收研报的仓库管理员**，
我想要 **将 `EMAIL_TO`、`EMAIL_ENABLED`、`LLM_MODEL` 等非密钥配置迁移至明文可见且可原位编辑的 GitHub `Repository variables`（支持每行一个邮箱或中英文逗号/分号分隔，并支持临时追加收件人）**，
以便 **随时看清当前已配置过哪些邮箱地址并直接在其后追加或删减，无需凭记忆盲填覆盖**。

### US-002: 三层配置优先级与平滑兼容
作为 **维护多环境运行的开发者**，
我想要 **系统按「环境变量（GitHub Variables 优先，旧 Secrets 兼容回退） > 仓库 `config/radar_defaults.json` 公开默认配置 > 代码内置安全兜底」三层顺序加载配置**，
以便 **既能分层清晰管理密钥、可编辑变量与工程默认值，又不会在迁移过渡期中断已有推送**。

### US-003: 公开仓库静态快照中的收件人邮箱脱敏
作为 **在公开 GitHub 仓库托管 GitHub Pages 看板的用户**，
我想要 **写入 `notification_results` 静态 JSON 的邮件发送回执自动对收件邮箱做局部掩码脱敏（如 `ya***01@qq.com`）**，
以便 **确认多邮箱投递成功的同时，防止公开仓库中的 JSON 文件泄漏完整私人邮箱地址**。

---

## 业务规则（BR）

- **BR-FD004-01（三层配置职责边界）**：
  1. `Repository secrets`：仅存放 `LLM_API_KEY`、`SMTP_PASSWORD`、`RESEND_API_KEY`、`SERVERCHAN_SENDKEY`、`PUSHPLUS_TOKEN`、`*_WEBHOOK_URL` 等只写高敏凭证；
  2. `Repository variables`：存放 `EMAIL_TO`、`EMAIL_TO_EXTRA`、`EMAIL_ENABLED`、`EMAIL_FROM`、`SMTP_USERNAME`、`SMTP_HOST`、`SMTP_PORT`、`LLM_MODEL`、`LLM_BASE_URL`、`HIGH_ROI_THRESHOLD`、`ENABLE_HIGH_ROI_ALERT`；GitHub Actions 中采用 `${{ vars.KEY || secrets.KEY }}` 平滑回退；
  3. `config/radar_defaults.json`：存放不含个人隐私的仓库级默认工程参数；当环境变量为空字符串或未设置时自动回退至该文件对应默认值。
- **BR-FD004-02（多分隔符收件人解析与去重）**：`parse_email_recipients` 必须同时兼容换行符（`\n` / `\r\n`）、英文逗号 `,`、中文全角逗号 `，、`、英文/中文分号 `;` / `；` 合并解析 `EMAIL_TO` 与可选增量 `EMAIL_TO_EXTRA`，剔除空白与不含 `@` 的无效项，并按大小写不敏感规则保序去重。
- **BR-FD004-03（公开回执邮箱脱敏）**：`NotificationDispatcher` 返回并持久化的邮件投递回执 `detail` 严禁包含完整明文邮箱地址，必须经 `mask_email_address` 脱敏并标注实际投递收件人总数。

---

## 验收标准（AC）

### AC-FD004-001: 三层配置加载与空白环境变量安全回退 [类型: 配置解析] [状态: DONE]
WHEN `get_default_raw_settings()` 在环境变量未设置或传入空字符串（如 GitHub Actions 未定义对应 Variable/Secret 时展开为 `""`）的场景下加载配置
THEN 系统自动从 `config/radar_defaults.json` 读取非隐私默认参数（如 `smtp_host`、`smtp_port`、`high_roi_threshold`、`email_enabled`），当环境变量显式非空时覆盖默认值。

### AC-FD004-002: 多行与中英文标点收件邮箱解析、增量追加与保序去重 [类型: 输入解析] [状态: DONE]
WHEN `EMAIL_TO` 与可选 `EMAIL_TO_EXTRA` 包含换行符、英文逗号 `,`、中文逗号 `，`、分号 `;` / `；` 或重复邮箱地址
THEN `parse_email_recipients` 正确拆解全部有效邮箱、合并 `EMAIL_TO_EXTRA` 并按不区分大小写规则保序去重；IF 列表包含空行或无 `@` 的无效片段，THEN 自动忽略无效片段而不影响其余合法收件人投递。

### AC-FD004-003: 邮件投递结果回执隐私脱敏与静态快照无明文泄漏 [类型: 隐私安全] [状态: DONE]
WHEN `NotificationDispatcher` 通过 SMTP 或 Resend 投递邮件并生成 `notification_results`，以及检查仓库静态快照 `frontend/data/latest.json` 与 `frontend/data/reports/*.json`
THEN 回执 `detail` 中的邮箱本地名均被局部掩码（如 `ya***01@qq.com`）且展示收件箱数量，公开静态 JSON 文件中零完整明文私人收件邮箱暴露。

### AC-FD004-004: GitHub Actions `vars优先+secrets兼容` 工作流与前端分层指引同步 [类型: 工作流与UI] [状态: DONE]
WHEN 检查 `.github/workflows/ai_opportunity_radar.yml` 与前端设置面板 `frontend/index.html`
THEN 工作流对 `EMAIL_ENABLED`、`EMAIL_TO`、`LLM_MODEL`、`HIGH_ROI_THRESHOLD` 等可编辑配置均优先读取 `vars.*` 并保留 `secrets.*` 向下兼容及 `workflow_dispatch` 临时追加收件人输入 `extra_email_to`；前端设置页清晰展示「Secrets 密钥 vs Variables 可编辑变量」分层配置指引。
