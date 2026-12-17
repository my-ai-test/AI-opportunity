---
title: "AI 机会雷达 API 接口规格"
type: spec
scope: api
version: "2.0"
status: "approved"
created: "2026-12-15"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
data_spec_ref: "SDD/01-specs/DATA_SPEC.md v2.0"
---

# API 接口规格（API_SPEC v2.0）

## 1. 既有核心端点（v1 保持向后兼容）
- `GET /api/health`：健康与运行模式检测
- `GET /api/meta`：五层技术栈、六大变现赛道与机会市场阶段元数据定义
- `GET /api/reports` / `GET /api/reports/latest` / `GET /api/reports/{report_id}`：周期研报查询
- `GET /api/reports/{report_id}/email-preview`：响应式 HTML 邮件预览
- `PATCH /api/opportunities/{fingerprint}/state`：收藏、个人备注更新
- `POST /api/runs/trigger` & `GET /api/runs/{run_id}`：触发多 Agent 管线（现包含自动入库机会市场与高优候选沙箱自动冒烟实验）
- `GET /api/settings` / `PUT /api/settings` / `POST /api/notifications/test`：系统配置与推送测试

## 2. 新增：机会市场与沙箱调试端点契约（FD-001）

### 2.1 `GET /api/marketplace`
- **功能**：查询分层分级机会市场全景列表与漏斗统计计数
- **查询参数**：
  - `stage`（可选）：`ALL | L0_CANDIDATE | L1_SANDBOX | L2_FEASIBLE | L3_HIGH_VALUE | FALSIFIED`
  - `tier`（可选）：`ALL | S | A | B | C`
  - `track`（可选）：六大变现赛道枚举值
- **响应 `200 OK`**：
  ```json
  {
    "funnel_counts": {
      "L0_CANDIDATE": 2,
      "L1_SANDBOX": 1,
      "L2_FEASIBLE": 3,
      "L3_HIGH_VALUE": 1,
      "FALSIFIED": 0
    },
    "tier_counts": { "S": 2, "A": 4, "B": 1, "C": 0 },
    "items": [ /* MarketplaceOpportunity[] */ ]
  }
  ```

### 2.2 `GET /api/marketplace/{fingerprint}`
- **功能**：获取单个市场机会详情、完整历史沙箱实验记录（`experiments`）与阶段流转审计轨迹
- **错误码**：`404 Not Found`（未找到对应 `fingerprint`）

### 2.3 `GET /api/sandbox/presets`
- **功能**：返回六大变现赛道对应的沙箱验证探针元数据及可调调试参数模板（字段名、标签、默认值、说明）
- **响应 `200 OK`**：`{ "presets": { "<track>": { "probe_name": "...", "fields": [...] } } }`

### 2.4 `POST /api/sandbox/run`
- **功能**：对指定机会执行参数化真机沙箱实验与调试探针
- **请求 Schema**：
  ```json
  {
    "fingerprint": "opp_xxxxxxxxxxxx",
    "params": { "target_url": "https://example.com", "price_yuan": 199 },
    "auto_transition": true
  }
  ```
- **行为与状态流转**：
  - 执行对应赛道的真机验证探针，记录 `SandboxExperimentResult`。
  - 若 `auto_transition=true`：
    - 当 `result.passed == true` 且当前处于 `L0_CANDIDATE` 或 `L1_SANDBOX` 时，自动通过 Gate 1 晋升至 `L2_FEASIBLE`；
    - 当 `result.passed == false` 且当前处于 `L0_CANDIDATE` 时，流转至 `L1_SANDBOX` 等待用户调参复测。
  - 同步刷新 `frontend/data/marketplace.json` 静态快照。
- **响应 `200 OK`**：`{ "experiment": SandboxExperimentResult, "opportunity": MarketplaceOpportunity }`

### 2.5 `POST /api/marketplace/{fingerprint}/transition`
- **功能**：对机会执行受门禁约束的阶段晋升、降级或证伪淘汰
- **请求 Schema**：
  ```json
  {
    "target_stage": "L2_FEASIBLE | L3_HIGH_VALUE | L1_SANDBOX | FALSIFIED",
    "reason": "流转依据或证伪原因说明"
  }
  ```
- **门禁拦截规则**：
  - 目标为 `L2_FEASIBLE` 或 `L3_HIGH_VALUE` 时，若该机会没有任何 `passed == true` 的沙箱实验记录，**必须拒绝并返回 `HTTP 422 Unprocessable Entity`**（严格执行「未经实验验证可行，严禁进入可实现与高价值阶段」）。
  - 目标为 `L3_HIGH_VALUE` 且校验通过时，自动生成符合 `openSDD` 格式的 `sdd_spec_draft`（`L1-FEATURE_SPEC.md` 草案）。
  - 目标为 `FALSIFIED` 时，必须记录 `falsified_reason`，供后续 Agent 2 生成变现方案时作为负向避坑约束。

### 2.6 `GET /api/marketplace/{fingerprint}/sdd-spec`
- **功能**：获取或实时生成该高价值机会的 `openSDD` Feature Spec 立项规格 Markdown 文本
- **响应 `200 OK`**：`{ "fingerprint": "...", "spec_markdown": "...", "suggested_path": "SDD/01-specs/features/FD-..." }`

### 2.7 `POST /api/marketplace/compact`（FD-003）
- **功能**：对机会市场存量条目执行幂等跨期同源去重与择优归并（保留最高已验证阶段、实测证据与收藏备注，累加 `report_occurrences` 并记录 `merged_titles`），同步刷新 `frontend/data/marketplace.json`。
- **请求体**：无（空请求或 `{}`）
- **响应 `200 OK`**：
  ```json
  {
    "merged_count": 4,
    "remaining_count": 10,
    "merged_pairs": [
      {
        "kept_fingerprint": "opp_0f180db43a15",
        "merged_fingerprint": "opp_9417dcbb1eba",
        "merged_title": "飞书/Notion 行业自动化监控订阅系统"
      }
    ]
  }
  ```

## 3. 买单需求线索与 L3 投产交付工坊端点契约（FD-005）

### 3.1 `GET /api/leads`
- **功能**：获取最新研报与采集池中的高确定性买单需求线索（`signal_intent == "payable_lead"`，含带金额开源悬赏单及社区业务痛点求助）
- **查询参数**：`track`（可选，`ALL` 或六大变现赛道枚举值）
- **响应 `200 OK`**：`{ "count": 6, "leads": [ /* SourceSignal[] */ ] }`

### 3.2 `GET /api/studio/{fingerprint}/package`
- **功能**：为指定市场机会实时构建完整《可商用投产与上架交付包》（含带成本硬熔断的 `pipeline_runner.py`、三级定价与冷启动破冰话术、首批交付样稿、`openSDD` 专案规格及关联买单线索）
- **错误码**：`404 Not Found`（未找到对应 `fingerprint`）
- **响应 `200 OK`**：`StudioPackage` JSON 对象

### 3.3 `GET /api/studio/{fingerprint}/download.zip`
- **功能**：将指定机会的完整商业投产工程包打包为标准 `.zip` 文件流式下载
- **错误码**：`404 Not Found`（未找到对应 `fingerprint`）
- **响应 `200 OK`**：`Content-Type: application/zip`，`Content-Disposition: attachment; filename="ai-venture-<slug>.zip"`

## 4. 实盘营收成本对账账本与生存飞轮端点契约（FD-006）

### 4.1 `GET /api/ledger/summary`
- **功能**：获取超级个体月度生存净利目标达成率、当月及累计实盘营收/算力成本/净利润、盈利赢家数、止损预警数及最近流水明细（可选 `fingerprint` 参数过滤单专案流水）
- **响应 `200 OK`**：`SurvivalLedgerSummary` JSON 对象

### 4.2 `POST /api/ledger/entries`
- **功能**：手动录入一笔专案实盘收入（`revenue`）、实耗成本（`cost`）或实操出单尝试（`attempt`），自动重算该机会实盘健康度与市场综合价值分
- **错误码**：`404 Not Found`（未找到对应 `fingerprint`）
- **响应 `200 OK`**：`{ "entry": LedgerEntry, "deduplicated": bool, "opportunity": MarketplaceOpportunity, "summary": SurvivalLedgerSummary }`

### 4.3 `POST /api/ledger/webhook`
- **功能**：接收自动化生产脚本或外部收款/联盟订单 Webhook 回传，按 `(fingerprint, external_order_id)` 严格幂等去重；若配置了 `LEDGER_WEBHOOK_SECRET`，校验请求头 `X-Webhook-Secret`
- **错误码**：`401 Unauthorized`（Webhook 密钥不匹配）、`404 Not Found`（未知 `fingerprint`）
- **响应 `200 OK`**：同 `4.2`

### 4.4 `PUT /api/ledger/target`
- **功能**：设置个人月度生存净利目标金额（人民币 `monthly_target_yuan`）
- **响应 `200 OK`**：更新后的 `SurvivalLedgerSummary`

## 5. 买方实单线索跟单转化 CRM 与定制破冰提案端点契约（FD-007）

### 5.1 `PATCH /api/leads/{lead_id}/state`
- **功能**：更新指定买单需求线索的跟单阶段（`new | contacted | negotiating | won | archived`）、关联机会 `linked_fingerprint`、成交金额 `deal_amount_yuan` 与跟进备注 `follow_up_note`；当设为 `won` 且 `deal_amount_yuan > 0` 时，自动按 `lead_won_{lead_id}` 幂等记入实盘营收账本。
- **错误码**：`404 Not Found`（传入的 `linked_fingerprint` 非空但在机会市场中不存在）
- **响应 `200 OK`**：`{ "state": LeadCrmState, "ledger_recorded": bool, "deduplicated": bool, "summary": SurvivalLedgerSummary | null }`

### 5.2 `POST /api/leads/pitch`
- **功能**：结合具体买单线索痛点/悬赏信息与目标市场机会的沙箱实测指标，一键生成高针对性定制破冰开发信 / 悬赏认领提案。
- **错误码**：`404 Not Found`（目标 `fingerprint` 不存在）
- **响应 `200 OK`**：`TailoredLeadPitch` JSON 对象

## 6. 静态-云端账本批量幂等同步与实盘经营早报契约（FD-008）

### 6.1 `POST /api/ledger/import`
- **功能**：批量幂等导入合并前端导出的 `ledger.json` 流水数组与可选 `monthly_target_yuan`，按 `entry_id` 与 `(fingerprint, external_order_id)` 双重防重，自动重算关联机会健康度并刷新静态快照。
- **响应 `200 OK`**：`{ "imported_count": int, "skipped_count": int, "summary": SurvivalLedgerSummary }`

## 7. 单场景首单真机实战交付与带证据破冰端点契约（FD-009）

### 7.1 `POST /api/studio/{fingerprint}/execute`
- **功能**：针对指定机会专案与真实客户目标输入（`target_input`：独立站 URL、GitHub 悬赏 Issue URL、实时情报源 URL 或社媒选题）执行单场景深度真机交付，产出可直接发送给买方的成品文件（`.md` 修复补丁包 / 悬赏认领包 / 多维表样刊 或 `.html` 6 页 `3:4` 视觉杂志套卡）、客观实测证据清单（`evidence_items`）、合规质检结果及自动嵌入实测证据的破冰开发信（`proof_based_pitch_subject` / `proof_based_pitch_body`）。
- **请求体**：`StudioLiveExecuteRequest`
- **错误码**：`404 Not Found`（目标 `fingerprint` 不存在）；`400 Bad Request`（`target_input` 为空或单次成本触发硬熔断）
- **响应 `200 OK`**：`StudioLiveExecuteResponse` JSON 对象

## 8. 云端交付成品库与端到端零 Gap 收敛审计端点契约（FD-010）

### 8.1 `GET /api/studio/deliveries`
- **功能**：读取由 `python -m backend.cli deliver` 或 GitHub Actions `execute_delivery.yml` 生成并持久化的云端真机交付成品记录列表（支持可选 `?fingerprint=` 过滤）。
- **响应 `200 OK`**：`{ "count": int, "deliveries": list[CloudDeliveryRecord] }`

### 8.2 `GET /api/audit/readiness`
- **功能**：运行 `MonetizationReadinessAuditor` 九维端到端变现闭环不变量自检（含 `CHK_E2E_USER_JOURNEY`），返回当前系统与静态快照是否达到零 Gap 收敛状态。
- **响应 `200 OK`**：`MonetizationReadinessReport` JSON 对象

## 9. 售后客户反馈采集与产品持续优化闭环端点契约（FD-011）

### 9.1 `GET /api/feedback`
- **功能**：查询售后客户反馈与待落地产品优化改进项列表（支持可选 `?fingerprint=` 与 `?status=open|applied` 过滤）。
- **响应 `200 OK`**：`{ "count": int, "open_count": int, "applied_count": int, "feedbacks": list[OpportunityFeedbackEntry] }`

### 9.2 `POST /api/feedback`
- **功能**：为指定专案记录一条真实买方反馈（好评续费信号、误报噪音/缺陷、新需求或流失预警）及派生的改进动作（`action_item`），自动刷新 `frontend/data/feedbacks.json` 以供次日 `Agent 2` 读取进化。
- **请求体**：`FeedbackCreateRequest`（`fingerprint`、`customer_source`、`feedback_type`、`content`、`action_item`）
- **错误码**：`404 Not Found`（目标 `fingerprint` 不存在，`detail.errorCode = "errorcode.radar.feedback.opportunityNotFound"`）
- **响应 `200 OK`**：`{ "feedback": OpportunityFeedbackEntry, "open_count": int, "applied_count": int }`

### 9.3 `PATCH /api/feedback/{feedback_id}`
- **功能**：更新指定客户反馈的改进落地状态（`"open" -> "applied"` 或修订 `action_item`）。
- **请求体**：`FeedbackUpdateRequest`（`status`、`action_item` 可选）
- **错误码**：`404 Not Found`（`feedback_id` 不存在，`detail.errorCode = "errorcode.radar.feedback.feedbackNotFound"`）
- **响应 `200 OK`**：`{ "feedback": OpportunityFeedbackEntry }`

### 9.4 `POST /api/feedback/import`
- **功能**：批量幂等导入合并纯静态前端导出的 `feedbacks.json` 记录数组并刷新静态快照。
- **请求体**：`FeedbackImportRequest`（`feedbacks: list[dict]`）
- **响应 `200 OK`**：`{ "imported_count": int, "skipped_count": int }`

## 10. 场景 1 飞书高续费订阅抢滩专线端点契约（FD-013）

### 10.1 `GET /api/beachhead/patrol`
- **功能**：读取最新生成的双黄金垂域抢滩巡检报告（`BeachheadPatrolReport`，涵盖 `med_gov_tender` 医疗器械/高校政采招投标雷达与 `cross_border_ecom` 跨境竞品断货调价雷达、7 列飞书多维表记录、富交互群卡片 JSON 及闲鱼/私信收单话术包）；若快照尚未存在则即时构建并持久化 `frontend/data/beachhead_patrol.json`。
- **响应 `200 OK`**：`BeachheadPatrolReport` JSON 对象

### 10.2 `POST /api/beachhead/patrol`
- **功能**：触发场景 1 飞书高续费订阅抢滩实时/离线巡检（支持指定 `wedge: "all" | "med_gov_tender" | "cross_border_ecom"`、可选自定义检索词/竞品域名 `custom_query`，以及可选飞书 Webhook 卡片直推），并刷新 `frontend/data/beachhead_patrol.json`。
- **请求体**：`BeachheadPatrolRequest`
- **错误码**：`400 Bad Request`（`wedge` 非法）
- **响应 `200 OK`**：更新后的 `BeachheadPatrolReport` JSON 对象

## 11. 飞书活文档双向交互 × 闲鱼双模 × 小红书 L1+L2 全渠道自动化端点契约（FD-015）

### 11.1 `GET /api/omnichannel/packages`
- **功能**：读取双切口全渠道自动分发与交付配置包（`OmnichannelDistributionReport`：包含飞书在线云文档状态、模式 A Cloudflare Worker 网关代码、模式 B `WSClient` 启动入口、闲鱼 Stage A `1080×1080` 首图 SVG/净化文案 + Stage B 闲管家 OpenAPI 负载、小红书未开店冷启动/千帆预置 SPU + L1 `3:4` 套卡 + L2 本机 CDP 创作者草稿投递脚本）。
- **响应 `200 OK`**：`OmnichannelDistributionReport` JSON 对象

### 11.2 `POST /api/omnichannel/feishu/callback`
- **功能**：统一处理飞书开放平台 `url_verification` `challenge` 握手、富交互卡片按钮点击回传（`card.action.trigger`：`mark_valuable` / `mute_item` / `add_source` / `trigger_patrol`）及群机器人 `@指令`（`im.message.receive_v1`），实时更新 `frontend/data/beachhead_sources.json` 与 `feedbacks.json` 并在 `<3s` 内返回飞书卡片 Toast 更新响应。
- **响应 `200 OK`**：飞书标准 `challenge` JSON 或卡片即时 Toast / 原地卡片刷新 JSON

### 11.3 `POST /api/omnichannel/goofish/webhook`
- **功能**：接收闲管家（`open.goofish.pro`）订单支付回调（`order_paid`），核验 MD5 签名后自动返回/触发 3 秒发卡内容（永久飞书在线云文档只读链接 + 定制填报入口）并按幂等订单号自动向 `RevenueLedgerService` 记入成交营收与通道费。
- **错误码**：`401 Unauthorized`（签名不匹配）
- **响应 `200 OK`**：`{ "ok": true, "order_no": str, "delivery_message": str, "ledger_recorded": bool }`

## 12. 目标人群鱼塘雷达与全渠道获客增长引擎端点契约（FD-017）

### 12.1 `GET /api/acquisition/kit`
- **功能**：读取双黄金切口（`cross_border_ecom` / `med_gov_tender`）全渠道精准获客弹药包（`CustomerAcquisitionReport`：包含目标买单人群分层画像与鱼塘地图、每个切口 5 套 SEO 搜索截流商品卡、知无不言/垂直社区实盘干货复盘长帖、靶向准客户布尔检索指令 + 1v1 狙击破冰信、7 天每日 30 分钟冷启动作战表及外部买方免登诊断着陆页 `buyer.html` 各渠道 UTM 追踪链接）。
- **响应 `200 OK`**：`CustomerAcquisitionReport` JSON 对象



