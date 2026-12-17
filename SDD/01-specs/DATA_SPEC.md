---
title: "AI 机会雷达数据模型规格"
type: spec
scope: data-model
version: "2.0"
status: "approved"
created: "2026-12-15"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# 数据模型规格（DATA_SPEC v2.0）

## 1. 存储双轨机制

- **服务端常驻持久化**：SQLite（`data/radar.db`），包含 `reports`、`opportunity_states`、`alert_history`、`settings_overrides`、`run_jobs` 以及新增的 `marketplace_items`、`sandbox_experiments`、`stage_transitions`。
- **GitHub Pages 静态同步层**：`frontend/data/marketplace.json`（完整导出机会市场条目、最新实验快照、各阶段漏斗计数与证伪库摘要），并在无状态 CI 容器启动时自动反向导入合并至 SQLite（与 `reports_index.json` 一致，防止跨容器状态丢失）。所有导出至 `frontend/data/` 公开目录的 `notification_results` 邮件回执均自动对收件邮箱做局部掩码脱敏（FD-004）。
- **三层运行配置源（FD-004）**：仓库公开默认配置文件 `config/radar_defaults.json`（非隐私基线参数）→ GitHub `Repository variables`（可随时查看并原位追加的开关与收件邮箱列表 `EMAIL_TO` / `EMAIL_TO_EXTRA`）→ GitHub `Repository secrets`（只写加密 API Key、授权码与 Webhook 令牌）。

## 2. 沙箱实验与机会市场核心实体

### 2.1 `MarketStage`（市场流转阶段枚举）
- `L0_CANDIDATE`：L0 洞察候选池
- `L1_SANDBOX`：L1 沙箱调试中
- `L2_FEASIBLE`：L2 可实现机会库（需通过沙箱实验硬门禁）
- `L3_HIGH_VALUE`：L3 高价值重点投入（已生成 `openSDD` 立项规格草案）
- `FALSIFIED`：证伪淘汰库（记录证伪根因反哺上游 Agent）

### 2.2 `ValueTier`（机会价值分级枚举）
- `S`：战略级（综合价值分 >= 86）
- `A`：高优级（综合价值分 78 - 85）
- `B`：稳健级（综合价值分 68 - 77）
- `C`：观察级（综合价值分 < 68）

### 2.3 `UnitEconomicsLedger`（单笔实测经济账本）
- `unit_name`: 结算单元名称（如 `单篇虚拟资料转化`、`单个悬赏PR`、`单份诊断工单`、`单条60s漫剧`）
- `gross_revenue_yuan`: 单笔预估毛收入（人民币折算）
- `api_compute_cost_yuan`: 实测/核算单次 API 与算力成本
- `platform_fee_yuan`: 平台抽成或渠道损耗
- `net_profit_yuan`: 单笔净毛利
- `net_margin_pct`: 实测净毛利率（%）
- `execution_latency_ms`: 探针实测执行耗时（毫秒）

### 2.4 `SandboxExperimentResult`（沙箱实验执行证据）
- `experiment_id`: 唯一实验编号（`exp_...`）
- `fingerprint`: 关联机会指纹（`opp_...`）
- `track`: 所属变现赛道
- `probe_name`: 执行的验证探针名称
- `executed_at`: 执行时间（ISO / UTC+8）
- `execution_mode`: `"auto_smoke"`（云端跑批自动冒烟）或 `"interactive_debug"`（手动调参调试）
- `params`: 本次实验输入的可调调试参数字典
- `passed`: 布尔值（全部关键断言通过且净毛利率 > 0 且 `feasibility_score >= 70`）
- `feasibility_score`: 0-100 实测可行性总分
- `assertions`: `list[SandboxAssertion]`（逐项断言：目标可达性、交付物质量/合规、成本毛利正收益等）
- `ledger`: `UnitEconomicsLedger`
- `sample_artifact_title`: 真实生成样稿标题
- `sample_artifact_type`: `"html_card" | "markdown_report" | "code_plan" | "storyboard_json"`
- `sample_artifact_content`: 真实生成的样稿内容（供看板调试台直接可视化预览）
- `debug_logs`: 探针分步执行日志数组
- `failure_root_cause`: 若未通过，明确输出阻塞根因
- `next_tuning_hint`: 下一步调参或改进建议

### 2.5 `MarketplaceOpportunity`（机会市场持久档案）
- 聚合 `MonetizationOpportunity` 基础信息 + 市场流转态：
- `stage`: `MarketStage`
- `value_tier`: `ValueTier`
- `theoretical_roi_score`: Agent 2 理论 ROI 评分（0-100）
- `empirical_feasibility_score`: 沙箱最新实测可行性评分（未实验时为 `None`）
- `composite_value_score`: 综合价值评分（未实验时按理论分折算上限；实验通过后 `round(0.4*theoretical + 0.4*empirical + 0.2*automation)`）
- `experiment_count` / `pass_count` / `fail_count`
- `latest_experiment`: `SandboxExperimentResult | None`
- `falsified_reason`: 证伪淘汰原因
- `sdd_spec_draft`: 晋升 `L3_HIGH_VALUE` 时自动生成的 `openSDD` Feature Spec Markdown 文本
- `transition_history`: `list[StageTransitionRecord]`
- `canonical_key`: 剥离括号副标题与通用噪音词后的同赛道规范化业务键（FD-003）
- `merged_titles`: 跨期自动归并至该主档案的历史同源变体标题数组（FD-003）
- `sandbox_params_hint`: 面向该细分机会定制的沙箱探针默认测算参数建议字典（FD-003；同字段亦存在于 `MonetizationOpportunity`，配合 `matched_fingerprint` 支持 Agent 2 显式跨期演进绑定）

### 2.6 `SourceSignal` 买单需求线索增强字段（FD-005）
- `signal_intent`: `"tech_supply"`（技术/论文供给信号）或 `"payable_lead"`（可直接切入报价或变现的买单需求线索，如开放悬赏单、`Ask HN` 付费痛点求助）
- `estimated_payout`: 提取出的赏金金额或商业预算描述（如 `"$250"`、`"工具订阅痛点"`）
- `monetization_tracks`: 适配的变现赛道标识数组

### 2.7 `StudioPackage`（L3 可商用投产与上架交付包，FD-005）
- `fingerprint` / `project_slug` / `title` / `track`
- `recommended_pricing_tiers`: 三级梯度定价方案（引流体验款 / 主力标准款 / 高毛利包月或定制款）
- `cold_outreach_script`: 面向目标买家的破冰私信 / 开发信话术
- `matched_leads`: 当前关联的实时可切入买单需求线索列表
- `files`: `list[StudioArtifactFile]`（`path`、`description`、`language`、`content`，含内置成本硬熔断的 `pipeline_runner.py`、`storefront_and_outreach.md`、`README.md`、`.env.example`、样稿及 `SDD/spec.md`）

### 2.8 `LedgerEntry` 与 `SurvivalLedgerSummary`（实盘经营对账账本，FD-006）
- SQLite `ledger_entries` 表与静态同步快照 `frontend/data/ledger.json`：
- `LedgerEntry`: `entry_id`、`fingerprint`、`track`、`entry_type`（`"revenue" | "cost" | "attempt"`）、`amount_yuan`、`units`、`channel`、`external_order_id`（幂等去重键）、`note`、`recorded_at`
- `MarketplaceOpportunity` 实盘聚合字段：`realized_revenue_yuan`、`realized_cost_yuan`、`realized_net_profit_yuan`、`realized_order_count`、`realized_attempt_count`、`realized_health_status`（`"untested_live" | "in_trial" | "proven_winner" | "stop_loss_warning"`）
- `SurvivalLedgerSummary`: `monthly_target_yuan`（默认 `15000.0`）、当月与累计营收/成本/净利、`target_progress_pct`、`proven_winner_count`、`stop_loss_warning_count`、`recent_entries`

### 2.9 `LeadCrmState` 与 `TailoredLeadPitch`（买方实单线索跟进转化 CRM，FD-007）
- SQLite `lead_states` 表与静态快照 `frontend/data/leads_crm.json`：
- `LeadCrmState`: `lead_id`、`crm_status`（`"new" | "contacted" | "negotiating" | "won" | "archived"`）、`linked_fingerprint`、`deal_amount_yuan`、`follow_up_note`、`updated_at`
- `SourceSignal` 补充可选跟单视图字段：`crm_status`（默认 `"new"`）、`linked_fingerprint`、`deal_amount_yuan`、`follow_up_note`
- `TailoredLeadPitch`: `lead_id`、`fingerprint`、`subject_line`、`pitch_body`、`recommended_tier`、`recommended_price`、`deliverable_hook`、`generated_mode`（`"llm"` | `"precision_template"`）

### 2.10 `SourceSignal` 可抢度评分与 `StudioLiveExecuteResponse`（单场景首单真机交付，FD-009）
- `SourceSignal` 首单精筛扩展字段：`readiness_score`（`0-100` 首单可抢度评分）、`competition_level`（`"low" | "medium" | "high"`）、`win_action_hint`（防踩坑与首单切入动作建议）
- `StudioPackage.files` 新增 `settlement_and_delivery.md`（客户报价验收单、自动发货/托管认领指令与防扯皮边界条款），且 `pipeline_runner.py` 升级至 v3（内置站点 10 维补丁生成、GitHub Issue 实时探测、情报源 `seen_state.json` 增量去重 + `--push-webhook` 卡片直推、3:4 视觉套卡 HTML 导出）
- `StudioLiveExecuteRequest`: `target_input`（必填，目标客户网址 / GitHub Issue URL / 情报源 URL / 细分选题）、`use_llm`（默认 `False`）、`max_cost_yuan`（可选熔断上限）、`custom_params`
- `StudioLiveExecuteResponse`: `run_id`、`fingerprint`、`track`、`target_input`、`artifact_filename`、`artifact_language`、`deliverable_content`、`evidence_summary`、`evidence_items`、`quality_passed`、`quality_warnings`、`unit_cost_yuan`、`llm_invoked`、`proof_based_pitch_subject`、`proof_based_pitch_body`、`settlement_checklist`

### 2.11 `CloudDeliveryRecord` 与 `MonetizationReadinessReport`（云端交付库与端到端零 Gap 审计，FD-010）
- `StageTransitionRecord.trigger` 扩展支持 `"auto_gate2"`（跨多期印证或实盘盈利的 S 级已验证机会自动晋升 `L3_HIGH_VALUE`）
- 静态云端交付快照 `frontend/data/deliveries/index.json` 与 `CloudDeliveryRecord`：`run_id`、`fingerprint`、`opportunity_title`、`track`、`target_input`、`artifact_filename`、`artifact_language`、`artifact_rel_path`、`evidence_summary`、`llm_invoked`、`unit_cost_yuan`、`proof_based_pitch_subject`、`proof_based_pitch_body`、`generated_at`
- `MonetizationReadinessReport`：`passed`、`score`（0-100）、`total_checks`、`passed_checks`、`gaps`、`checks`（`list[ReadinessCheckItem]`，覆盖端到端闭环不变量）

### 2.12 `EndToEndUserJourney` 与 `OpportunityFeedbackEntry`（全场景七阶端到端用户旅程与反馈进化闭环，FD-011）
- `UserJourneyStage`：`phase_no`（`1..7`）、`phase_code`、`phase_title`、`actor`、`actions`（`list[str]`）、`blocker_and_fallback`（受阻绕行与零门槛冷启动方案）、`completion_check`（阶段完成判据）
- `EndToEndUserJourney`（挂载于每条 `MonetizationOpportunity.user_journey` 与 `MarketplaceOpportunity.user_journey`）：
  - `account_and_registration`：平台账号注册类型、入口与工作空间初始化要求
  - `kyc_and_certification`：实名/保证金/等级/执照/税务表要求、审核耗时与无执照个人冷启动绕行方案
  - `workspace_and_asset_provisioning`：交付载体初始化建置（如飞书多维表格标准字段 Schema 与 OpenAPI 权限、店铺自动发货商品卡配置）
  - `payment_and_settlement`：收款渠道配置、触发动作、**资金到账周期（`T+0` / `T+3~7` / `Net-30`）与平台费率**
  - `delivery_and_acceptance_journey`：获客破冰、试阅样稿、正式交付与防扯皮验收路径
  - `feedback_collection_mechanism`：售中售后客户反馈采集触点与关键质量指标
  - `iteration_and_expansion_loop`：基于客户反馈的规则/Prompt 优化点、续费留存动作与高客单扩品路径
  - `stages`：长度为 `7` 的 `list[UserJourneyStage]`
- SQLite `opportunity_feedbacks` 表与静态快照 `frontend/data/feedbacks.json`：
  - `OpportunityFeedbackEntry`：`feedback_id`、`fingerprint`、`opportunity_title`、`track`、`customer_source`、`feedback_type`（`"positive" | "bug_or_noise" | "feature_request" | "churn_risk"`）、`content`、`action_item`（派生的产品改进优化点）、`status`（`"open" | "applied"`）、`created_at`、`resolved_at`
- `StudioPackage.files` 扩展至 9 份核心文件：在 `FD-011` `user_journey_playbook.md` 基础上新增 `commercial_wedge_valuation.md`（五维权威商业价值研判与黄金垂域切口作战报告）。

## 8. 五维权威商业价值与抢滩切口研判数据契约（FD-012）
- `MonetizationOpportunity.commercial_valuation` 与 `MarketplaceOpportunity.commercial_valuation`（`CommercialValuationAnalysis`）：
  - `methodology_stack`：采纳的五大权威商业方法论标识列表（`MIT Beachhead & Crossing the Chasm`、`JTBD & Ulwick ODI`、`Bottom-Up TAM/SAM/SOM`、`Reforge Four Fits`、`Simon-Kucher WTP`）
  - `winning_vertical_wedge`：锁定的黄金细分抢滩垂域切口
  - `why_this_wedge_wins`：为什么选该垂域（预算、痛点紧迫度、完整产品闭环、低巨头盘踞与相邻保龄球瓶延展性）
  - `success_case_archetype` / `failure_anti_pattern`：同方向真实有效成功标杆案例拆解 vs 典型泛化/错配失败反例拆解
  - `target_buyer_persona`：核心买单决策人画像（职位、业务体量与核心 JTBD 待办任务）
  - `odi_importance_score`（0-10）、`odi_satisfaction_score`（0-10）、`odi_opportunity_score`（0-20，`Importance + max(Importance - Satisfaction, 0)`）
  - `sam_user_volume` / `som_12m_target`：自下而上可计数目标用户总量（SAM）与超级个体 12 个月可触达成交盘（SOM）
  - `channel_persona_fit` / `channel_fit_score`（0-100）：Reforge 画像与平台匹配度分析
  - `reach_and_conversion_funnel`：平台信息接触几率与转化漏斗（曝光/触达率 → 点击/回复率 → 试阅/付费率 → 每百次触达成单期望）
  - `willingness_to_pay_analysis` / `wtp_value_anchor` / `wtp_score`（0-100）：Simon-Kucher 硬预算锚点与价值价格比倍数分析
  - `cvi_score`（0-100）与 `strategic_verdict`（`"主力抢滩直投" | "精准小切口试单" | "需收缩换道转型"`）

## 9. 场景 1 飞书高续费订阅抢滩专线与跨境 18 维情报矩阵数据契约（FD-013 & FD-014）
- 静态双切口实时情报快照 `frontend/data/beachhead_patrol.json`（对应 `BeachheadPatrolReport`）：
  - `BeachheadWedgeId`: `"med_gov_tender"`（医疗器械/高校科研政采招投标废标重招切口） | `"cross_border_ecom"`（跨境独立站/亚马逊精品卖家竞品断货与大幅调价切口）
  - `BeachheadAlertRecord`：`record_key`（14位 SHA1 幂等主键）、`wedge_id`、`priority`（`"P0高优" | "P1常规"`）、`signal_tag`、`title`、`buyer_or_brand`、`region_or_price`、`summary`、`win_action`、`source_url`、`captured_at`，以及 `FD-014` 跨境深水区结构化字段：`category`（细分品类赛道）、`sku_code`（竞品内部 SKU 编码）、`stock_detail`（变体有货比，如 `全线断货 (0/3 变体)` / `主力变体缺货 (1/3 变体·清尾货鉴别)`）、`current_price_usd`、`original_price_usd`、`discount_pct`、`merchandising_tags`（后台营销暗标与促销码解析）、`launch_lifecycle`（上架日期与在架生命周期）、`delta_status`（跨期状态流转）、`ad_hijack_keywords`（英文 PPC 截流词）、`est_commercial_impact`（量化抢单/保毛利商业价值）
  - `BeachheadWedgeSnapshot`：`wedge_id`、`wedge_title`、`pricing_anchor`、`target_buyer`、`patrol_cadence_policy`（分赛道巡检频率策略）、`delta_changed_count`、`has_material_delta`（是否发生实质跨期库存/价格/新品变化）、`records`（`list[BeachheadAlertRecord]`）、`bitable_records`、`bitable_csv`（`cross_border_ecom` 为 18 列数值透视级总监 CSV）、`feishu_interactive_card`、`idlefish_listing_copy`、`day5_renewal_pitch`、`cold_dm_pitch`
  - `BeachheadPatrolReport`：`fingerprint`（默认 `"opp_0f180db43a15"`）、`generated_at`、`wedges`（`dict[str, BeachheadWedgeSnapshot]`）

## 10. 飞书活文档双向交互、闲鱼双模与小红书 L1+L2 全渠道分发数据契约（FD-015）
- 双向交互动态信源与屏蔽配置 `frontend/data/beachhead_sources.json`（`BeachheadSourceRegistry`）：
  - `custom_cross_border_domains`: 客户通过飞书交互追加的跨境竞品域名列表
  - `custom_med_tender_keywords`: 客户通过飞书交互追加的政采省市/科室关键词列表
  - `muted_skus_or_terms`: 客户点击「⚠️误报屏蔽」后写入的过滤黑名单列表
  - `living_docx_urls`: 各切口绑定的永久飞书在线云文档只读链接映射
- 全渠道自动化分发快照 `frontend/data/omnichannel_packages.json`（`OmnichannelDistributionReport`）：
  - `feishu`: 包含双模回调配置、模式 A `cloudflare_worker_js` 源码、模式 B `ws_client_command`、带交互动作按钮的 `interactive_card_v2` 及在线云文档防复制策略说明
  - `idlefish`: 包含 Stage A `cover_svg_1080`（`1080×1080` 今日实盘首图）、`sanitized_title`、`sanitized_body`、`auto_delivery_card_msg` 与 Stage B 闲管家 `goofish_create_payload`
  - `xiaohongshu`: 包含 `shop_opened` 状态、未开店安全群聊/置顶评论钩子、预置千帆 `ark_spu_payload`、L1 6 页 `1080×1440` `cards_3x4_svgs` + 0 违禁词 `note_title` / `note_body` / `hashtags` 以及 L2 `l2_cdp_drafter_py` 本机住宅 IP 创作者草稿箱脚本源码

## 11. 目标人群鱼塘雷达、SEO 搜索截流矩阵与买方转化漏斗数据契约（FD-017）
- 静态全渠道获客弹药快照 `frontend/data/acquisition_kit.json`（对应 `CustomerAcquisitionReport`）：
  - `BuyerPersonaSegment`：细分买单决策人画像（`segment_id`、`role_title`、`company_scale_and_region`、`bleeding_pain_trigger`、`wrong_tech_keyword`、`real_buyer_search_keywords`、`fishpond_channels`、`wtp_anchor_and_cycle`）
  - `SearchInterceptSkuCard`：闲鱼/搜索端一品多挂 SEO 截流商品卡（`sku_angle`、`target_search_keywords`、`sanitized_title`、`sanitized_body`、`why_it_converts`）
  - `CommunityAuthorityPost`：高浓度垂直社区（知无不言 `wearesellers.com` / 医械同行圈 / V2EX 出海）零硬广干货引流神帖（`community_name`、`post_title`、`post_markdown`、`pinned_comment_hook`）
  - `SignalOutboundSniperPack`：基于当期真实断货/废标信号的 1v1 靶向狙击破冰包（`target_prospect_profile`、`boolean_search_dorks`、`sniper_subject`、`sniper_dm_body`）
  - `WedgeAcquisitionPlaybook`：单切口完整获客作战包（含 `personas`、`seo_sku_matrix` `>=5` 套、`community_posts`、`outbound_snipers`、`seven_day_calendar`、`funnel_projection` 及带 `utm_source` 的 `buyer_landing_urls`）




