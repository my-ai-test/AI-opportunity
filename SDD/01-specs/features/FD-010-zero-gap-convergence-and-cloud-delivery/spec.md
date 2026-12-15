---
title: "全赛道实单覆盖、L3 旗舰自动晋升、无后端云端 DeepSeek 交付工作流与端到端零 Gap 收敛门禁"
type: feature-spec
id: "010"
status: "approved"
priority: "P0"
created: "2026-12-15"
author: "AI Opportunity Team"
depends_on: ["001", "005", "006", "007", "008", "009"]
required_by: []
layer: "C"
mvp: true
release: "v2.5.0"
product_spec_ref: "SDD/01-specs/PRODUCT_SPEC.md v2.0"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# FD-010: 全赛道实单覆盖、L3 旗舰自动晋升、无后端云端 DeepSeek 交付工作流与端到端零 Gap 收敛门禁

## 概述

彻底消除「局部组件能跑但线上无后端静态模式或跨赛道落地仍存盲区」的最后一厘米差距，并把**多轮红蓝对抗自收敛机制**固化为可自动执行的工程硬门禁：
1. **六大赛道 100% 实单需求全覆盖与脏线索零容忍清洗**：严格拦截 `Tell HN` / `Show HN` / 软广自荐帖与近似标题刷屏帖，仅保留真实买方求助/采购提问；新增 `ensure_six_track_lead_coverage` 全赛道需求池补齐机制，确保 `video_generation`、`social_content_matrix`、`qa_revenue_share`、`auto_dev_delivery`、`problem_diagnosis`、`micro_saas_arbitrage` **全部 6 大赛道均具备高可抢度（`>= 65分`）可切入实单入口**；
2. **Gate 2 跨期印证 S 级旗舰自动晋升 `L3_HIGH_VALUE`**：打通四阶市场漏斗 `L2 → L3` 自动流转——对已通过沙箱真机门禁（`pass_count >= 1`）、达到 `S` 级（`composite_value_score >= 85`）、无止损预警且满足**跨期多轮印证（`report_occurrences >= 2`）或实盘首单盈利（`proven_winner`）**的旗舰专案，自动晋升至 `L3_HIGH_VALUE`（`trigger="auto_gate2"`）并自动生成 `openSDD` 立项规格书；
3. **GitHub Pages 纯静态六赛道 100% 交付对齐 + 云端 DeepSeek 真机交付工作流（`execute_delivery.yml`）**：补齐静态端 `buildClientLiveExecution` 中 `video_generation` 与 `qa_revenue_share` 的专属成品生成器及 `auto_dev_delivery` 的浏览器原生 CORS GitHub Issue API 实时探测；新增 `python -m backend.cli deliver` 与 `.github/workflows/execute_delivery.yml`，支持手机静态看板用户一键触发云端 GitHub Actions 调用 `secrets.LLM_API_KEY`（DeepSeek）与无跨域限制 HTTP 探针产出商用成品、回写 `frontend/data/deliveries/` 看板库并直推收件邮箱；同时补齐 `python -m backend.cli lead` 支持 `leads_crm.json` 云端同步；
4. **可执行端到端零 Gap 收敛审计器（`MonetizationReadinessAuditor` / `cli audit --strict`）**：对真实静态快照、六赛道服务端与静态端双模交付、六赛道 `.zip` AST 编译、L3 漏斗健康度、云端工作流及隐私脱敏执行 8 大硬不变量全自动审计，接入 CI 门禁与 `AGENTS.md` 多轮对抗自收敛协议。

**范围边界（Out of Scope）**:
- 遵循平台合规原则，不在云端工作流内自动向外部第三方平台发帖或提交 PR，所有成品均回写自有看板交付库或发送至用户自有配置邮箱。

---

## 用户故事

### US-001: 任选六大赛道任一专案在纯静态手机看板上都有干净实单与对应赛道成品
作为 **仅使用 GitHub Pages 手机看板与 GitHub Actions 的独立个体**，
我想要 **切换到视频、小红书、问答、开发、体检、微 SaaS 任一赛道都能看到干净无软广的高可抢度买单入口，并在浏览器本地或云端 DeepSeek 工作流产出与该赛道严格匹配的商用成品**，
以便 **无需自己买服务器常驻后端就能在任意擅长赛道跑通首单收款**。

### US-002: 跨多期被反复印证的 S 级机会自动晋升 L3 旗舰池
作为 **每日接收雷达研报的决策者**，
我想要 **系统自动把经过沙箱实测且跨多期印证的 S 级机会晋升至 `L3 高价值重点投入` 并备好 `openSDD` 规格书**，
以便 **一眼聚焦最值得重仓投入的 2~3 个旗舰现金牛专案**。

### US-003: 用自动化端到端审计门禁替代人工一轮轮提醒找 Gap
作为 **项目演进负责人**，
我想要 **每次代码变更与数据刷新都必须通过 `python -m backend.cli audit --strict` 八维闭环不变量审计**，
以便 **任何赛道缺线索、静态端分支漏写、快照截断或配置失配在交付前就被自动拦截清零**。

---

## 业务规则（BR）

- **BR-FD010-01（HN 买方线索纯净度与六赛道保底覆盖规则）**：`hn_demand` 采集必须剔除 `Tell HN:` / `Show HN:` / `Launch HN:` 及软广自荐句式，按归一化标题词根去重；全量采集与工坊线索查询必须覆盖全部 6 个 `MonetizationTrack`。
- **BR-FD010-02（Gate 2 自动晋升边界规则）**：`auto_promote_flagship_l3` 仅允许晋升同时满足 `stage == L2_FEASIBLE`、`pass_count >= 1`、`value_tier == S`、`composite_value_score >= 85`、`realized_health_status != "stop_loss_warning"` 且 `(report_occurrences >= 2 or realized_health_status == "proven_winner")` 的机会，单期首次出现（`report_occurrences == 1` 且未实盘盈利）的机会保持在 `L2_FEASIBLE`。
- **BR-FD010-03（端到端零 Gap 审计硬门禁）**：`MonetizationReadinessAuditor.run_full_audit()` 逐项核验 8 项端到端闭环不变量，任一项存在 Gap 时 `passed == False` 且 `cli audit --strict` 返回非零退出码。

---

## 验收标准（AC）

### AC-FD010-001: 买单线索脏数据清洗、六大赛道 100% 实单覆盖与 Gate 2 旗舰自动晋升 L3 [类型: 数据与状态机] [状态: DONE]
WHEN 运行信号清洗与 `ensure_six_track_lead_coverage` 以及 `MarketplaceService.auto_promote_flagship_l3`
THEN `Tell HN:` 吐槽帖、免费软广自荐帖及近似拼写重复帖被准确剔除，返回的 `payable_lead` 列表覆盖全部 6 个 `MonetizationTrack`；单次初筛机会保持在 `L2_FEASIBLE`，而满足 `report_occurrences >= 2`（或 `proven_winner`）的 S 级已验证机会自动晋升为 `L3_HIGH_VALUE`（`trigger == "auto_gate2"`）并生成非空 `sdd_spec_draft`。

### AC-FD010-002: 纯静态六赛道交付对齐、CLI 云端 DeepSeek 交付沉淀与线索 CRM 云端同步 [类型: 双模与云端闭环] [状态: DONE]
WHEN 在纯静态前端调用 `buildClientLiveExecution` 测试全部 6 个赛道，并通过子进程执行 `python -m backend.cli deliver` 与 `python -m backend.cli lead`
THEN 静态端 `video_generation` 输出分镜表与 `ffmpeg` 竖屏合成命令、`qa_revenue_share` 输出选购决策树与参数横评表（绝不穿透为监控样刊）、`auto_dev_delivery` 支持 GitHub Issue API 探测；`cli deliver` 成功生成交付成品落盘至 `deliveries/index.json` 与成品文件；`cli lead` 成功持久化跟单状态至 `leads_crm.json`；仓库包含合法的 `.github/workflows/execute_delivery.yml`。

### AC-FD010-003: 端到端零 Gap 自动审计器（`cli audit --strict` & `/api/audit/readiness`）与生产快照全绿通过 [类型: 收敛门禁] [状态: DONE]
WHEN 调用 `GET /api/audit/readiness` 或在子进程执行 `python -m backend.cli audit --strict` 审计当前仓库真实代码与 `frontend/data/` 生产快照
THEN 全部 8 项端到端变现闭环不变量（六赛道实单覆盖、零脏线索、L3 旗舰就绪、服务端六赛道真机交付、静态端六赛道交付对齐、六赛道 `.zip` AST 完整性、云端工作流完备性、早报与脱敏合规）全部 `passed == True`、`gaps == []`、`exitCode == 0`。

---

## 端点覆盖矩阵

| 端点 / 入口 | 方法 | AC 编号 | 覆盖层次 |
|---|---|---|---|
| `python -m backend.cli deliver` | CLI | AC-FD010-002 | L1, L3 |
| `python -m backend.cli lead` | CLI | AC-FD010-002 | L1, L3 |
| `python -m backend.cli audit --strict` | CLI | AC-FD010-003 | L1, L2, L3 |
| `/api/audit/readiness` | GET | AC-FD010-003 | L1, L2 |
| `/api/studio/deliveries` | GET | AC-FD010-002 | L1, L2 |
