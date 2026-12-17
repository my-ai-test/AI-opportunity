from __future__ import annotations

from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, Field


class TechLayer(str, Enum):
    L1_INFRA = "L1_INFRA"
    L2_MODEL = "L2_MODEL"
    L3_TOOLCHAIN = "L3_TOOLCHAIN"
    L4_CAPABILITY = "L4_CAPABILITY"
    L5_SCENARIO = "L5_SCENARIO"


TECH_LAYER_META: dict[str, dict[str, str]] = {
    TechLayer.L1_INFRA.value: {
        "code": "L1",
        "name": "算力与底层基建层",
        "short": "底层算力",
        "desc": "推理芯片、量化压缩、端侧NPU、低成本算力调度与API成本拐点",
    },
    TechLayer.L2_MODEL.value: {
        "code": "L2",
        "name": "基座模型与架构层",
        "short": "基座模型",
        "desc": "前沿推理模型、原生多模态架构、长记忆机制与高性价比开源小模型",
    },
    TechLayer.L3_TOOLCHAIN.value: {
        "code": "L3",
        "name": "框架、协议与工具链层",
        "short": "工程工具链",
        "desc": "MCP/A2A协议、Browser/Computer-Use沙箱、自动化编排与评测验证框架",
    },
    TechLayer.L4_CAPABILITY.value: {
        "code": "L4",
        "name": "核心能力原语层",
        "short": "能力原语",
        "desc": "高一致性视频合成、端到端编码修复、复杂根因诊断、拟人排版与实时语音",
    },
    TechLayer.L5_SCENARIO.value: {
        "code": "L5",
        "name": "应用场景与产品形态层",
        "short": "场景应用",
        "desc": "AI Native C端新形态、垂直行业无人化交付、跨境营销与超级个体产品",
    },
}


class OpportunityGrade(str, Enum):
    S = "S"  # 范式突破：跨过商业可用拐点，立即可抓窗口期
    A = "A"  # 红利窗口：1-3个月内具备明确效率差与套利空间
    B = "B"  # 趋势演进：值得技术储备与持续跟踪


class MonetizationTrack(str, Enum):
    VIDEO_GEN = "video_generation"
    AUTO_DEV = "auto_dev_delivery"
    PROBLEM_DIAGNOSIS = "problem_diagnosis"
    QA_REVENUE = "qa_revenue_share"
    SOCIAL_MATRIX = "social_content_matrix"
    MICRO_SAAS = "micro_saas_arbitrage"


MONETIZATION_TRACK_META: dict[str, dict[str, str]] = {
    MonetizationTrack.VIDEO_GEN.value: {
        "name": "AI 视频与内容生成变现",
        "short": "视频变现",
        "desc": "AI短剧/漫剧、无脸知识号、跨境带货短视频批量混剪与多语种分发",
    },
    MonetizationTrack.AUTO_DEV.value: {
        "name": "自动承接开发任务并交付",
        "short": "自动接单开发",
        "desc": "GitHub开源悬赏单(Bounties)、外包平台标准化脚本/插件/落地页自动开发测试与交付",
    },
    MonetizationTrack.PROBLEM_DIAGNOSIS.value: {
        "name": "问题诊断分析处理与验收",
        "short": "诊断与验收",
        "desc": "网站SEO/安全/性能自动巡检修复、日志故障根因排查、电商竞品数据分析工单交付",
    },
    MonetizationTrack.QA_REVENUE.value: {
        "name": "问答平台答题与分红激励",
        "short": "问答分红",
        "desc": "知乎好物/盐选赞赏、百度知道合伙人/百家号问答、海外Quora/专业社区高价值回答分润",
    },
    MonetizationTrack.SOCIAL_MATRIX.value: {
        "name": "小红书等社媒图文发帖变现",
        "short": "小红书/图文矩阵",
        "desc": "垂直赛道高审美图文卡片自动生成排版，联动虚拟资料自动发货、商单与买手带货佣金",
    },
    MonetizationTrack.MICRO_SAAS.value: {
        "name": "微工具与信息差自动化服务",
        "short": "微SaaS/信息差",
        "desc": "轻量化浏览器插件、飞书/Notion自动化模板售卖、垂直行业监控付费订阅",
    },
}


LeadCrmStatus = Literal["new", "contacted", "negotiating", "won", "archived"]


class SourceSignal(BaseModel):
    id: str
    source_type: Literal["huggingface", "arxiv", "github_repo", "hackernews", "github_bounty", "hn_demand", "curated"]
    source_label: str
    title: str
    url: str
    summary: str = ""
    metrics: str = ""
    published_at: str = ""
    tags: list[str] = Field(default_factory=list)
    signal_intent: Literal["tech_supply", "payable_lead"] = "tech_supply"
    estimated_payout: str = ""
    monetization_tracks: list[str] = Field(default_factory=list)
    crm_status: LeadCrmStatus = "new"
    linked_fingerprint: str = ""
    deal_amount_yuan: float = 0.0
    follow_up_note: str = ""
    readiness_score: int = Field(default=50, ge=0, le=100)
    competition_level: Literal["low", "medium", "high"] = "medium"
    win_action_hint: str = ""


class TechInsightItem(BaseModel):
    id: str
    layer: TechLayer
    layer_code: str
    layer_name: str
    grade: OpportunityGrade
    grade_label: str
    title: str
    summary: str
    breakthrough_point: str
    maturity_score: int = Field(ge=0, le=100, description="商业可用成熟度 0-100")
    cost_trend: str = Field(description="调用成本或算力门槛变化趋势")
    window_period: str = Field(description="红利窗口期预估")
    unlocked_capabilities: list[str] = Field(default_factory=list, description="向 Agent 2 传递的新解锁自动化能力")
    opportunity_hint: str
    sources: list[dict[str, str]] = Field(default_factory=list)


class WorkflowStep(BaseModel):
    step: int
    stage: str
    action: str
    automation_mode: Literal["全自动", "AI主导+人工抽检", "人工卡点确认"]


class UserJourneyStage(BaseModel):
    phase_no: int = Field(ge=1, le=7)
    phase_code: str
    phase_title: str
    actor: str
    actions: list[str] = Field(default_factory=list)
    blocker_and_fallback: str = ""
    completion_check: str = ""


class EndToEndUserJourney(BaseModel):
    account_and_registration: str
    kyc_and_certification: str
    workspace_and_asset_provisioning: str
    payment_and_settlement: str
    delivery_and_acceptance_journey: str
    feedback_collection_mechanism: str
    iteration_and_expansion_loop: str
    stages: list[UserJourneyStage] = Field(default_factory=list)


class CommercialValuationAnalysis(BaseModel):
    methodology_stack: list[str] = Field(default_factory=list)
    winning_vertical_wedge: str
    why_this_wedge_wins: str
    success_case_archetype: str
    failure_anti_pattern: str
    target_buyer_persona: str
    odi_importance_score: float = Field(ge=0.0, le=10.0)
    odi_satisfaction_score: float = Field(ge=0.0, le=10.0)
    odi_opportunity_score: float = Field(ge=0.0, le=20.0)
    sam_user_volume: str
    som_12m_target: str
    channel_persona_fit: str
    channel_fit_score: int = Field(ge=0, le=100)
    reach_and_conversion_funnel: str
    willingness_to_pay_analysis: str
    wtp_value_anchor: str
    wtp_score: int = Field(ge=0, le=100)
    cvi_score: int = Field(ge=0, le=100)
    strategic_verdict: Literal["主力抢滩直投", "精准小切口试单", "需收缩换道转型"]


class MonetizationOpportunity(BaseModel):
    id: str
    fingerprint: str
    track: MonetizationTrack
    track_name: str
    title: str
    tagline: str
    target_platforms: list[str]
    linked_insight_ids: list[str] = Field(default_factory=list)
    linked_tech_summary: str = ""

    # 核心 ROI 与财务指标
    roi_score: int = Field(ge=0, le=100, description="综合 ROI 评分 0-100")
    expected_monthly_revenue: str
    startup_cost: str
    payback_period: str
    gross_margin: str

    # 难度与自动化指标
    difficulty_score: int = Field(ge=1, le=10, description="落地综合难度 1-10，越低越容易上手")
    difficulty_level: Literal["低门槛快启动", "中等工程化", "高壁垒深水区"]
    automation_rate: int = Field(ge=0, le=100, description="全流程自动化占比 %")
    human_checkpoint: str = Field(description="唯一需要人工介入或审核的环节")

    # 实操 SOP 与 MVP 验证
    tech_stack_required: list[str] = Field(default_factory=list)
    workflow_steps: list[WorkflowStep] = Field(default_factory=list)
    mvp_48h_plan: list[str] = Field(default_factory=list, description="48小时最小闭环跑通行动清单")
    acceptance_and_settlement: str = Field(description="交付验收标准与回款结算机制")
    risk_warnings: list[str] = Field(default_factory=list)
    reference_links: list[dict[str, str]] = Field(default_factory=list)

    # 用户交互状态（收藏与执行跟进）
    bookmarked: bool = False
    user_status: Literal["new", "evaluating", "running", "validated", "archived"] = "new"
    user_note: str = ""
    is_high_roi_alert: bool = False
    matched_fingerprint: str = ""
    sandbox_params_hint: dict[str, Any] = Field(default_factory=dict)
    user_journey: EndToEndUserJourney | None = None
    commercial_valuation: CommercialValuationAnalysis | None = None


class IntelligenceReport(BaseModel):
    id: str
    title: str
    period_type: Literal["daily", "weekly", "manual"] = "daily"
    generated_at: str
    engine_mode: str
    executive_summary: str
    key_takeaways: list[str] = Field(default_factory=list)
    source_stats: dict[str, int] = Field(default_factory=dict)
    layer_counts: dict[str, int] = Field(default_factory=dict)
    high_roi_count: int = 0
    avg_automation_rate: int = 0
    tech_insights: list[TechInsightItem] = Field(default_factory=list)
    opportunities: list[MonetizationOpportunity] = Field(default_factory=list)
    raw_signals: list[SourceSignal] = Field(default_factory=list)
    notification_results: list[dict[str, Any]] = Field(default_factory=list)


class AppSettings(BaseModel):
    llm_api_key_masked: str = ""
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_model: str = "deepseek-chat"
    enable_scheduler: bool = True
    schedule_cron: str = "30 8 * * *"
    schedule_timezone: str = "Asia/Shanghai"
    enable_high_roi_alert: bool = True
    high_roi_threshold: int = 82
    email_enabled: bool = False
    smtp_host: str = "smtp.qq.com"
    smtp_port: int = 465
    smtp_username: str = ""
    smtp_use_ssl: bool = True
    email_from: str = ""
    email_to: str = ""
    has_smtp_password: bool = False
    has_resend_api_key: bool = False
    wecom_enabled: bool = False
    feishu_enabled: bool = False
    dingtalk_enabled: bool = False
    serverchan_enabled: bool = False
    pushplus_enabled: bool = False
    public_app_url: str = "http://localhost:8000"


class SettingsUpdateRequest(BaseModel):
    llm_api_key: str | None = None
    llm_base_url: str | None = None
    llm_model: str | None = None
    enable_scheduler: bool | None = None
    schedule_cron: str | None = None
    schedule_timezone: str | None = None
    enable_high_roi_alert: bool | None = None
    high_roi_threshold: int | None = None
    email_enabled: bool | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_use_ssl: bool | None = None
    email_from: str | None = None
    email_to: str | None = None
    resend_api_key: str | None = None
    wecom_webhook_url: str | None = None
    feishu_webhook_url: str | None = None
    dingtalk_webhook_url: str | None = None
    serverchan_sendkey: str | None = None
    pushplus_token: str | None = None
    public_app_url: str | None = None


# ==============================================================================
# FD-001: Opportunity Validation Sandbox & Tiered Opportunity Marketplace
# ==============================================================================


class MarketStage(str, Enum):
    L0_CANDIDATE = "L0_CANDIDATE"
    L1_SANDBOX = "L1_SANDBOX"
    L2_FEASIBLE = "L2_FEASIBLE"
    L3_HIGH_VALUE = "L3_HIGH_VALUE"
    FALSIFIED = "FALSIFIED"


MARKET_STAGE_META: dict[str, dict[str, str]] = {
    MarketStage.L0_CANDIDATE.value: {
        "code": "L0",
        "name": "L0 洞察候选池",
        "short": "洞察候选",
        "desc": "Agent 初筛产出的原始机会假设，尚未经沙箱实测",
    },
    MarketStage.L1_SANDBOX.value: {
        "code": "L1",
        "name": "L1 沙箱调试中",
        "short": "沙箱调试",
        "desc": "正在实验沙箱中调整业务/技术参数并验证交付闭环",
    },
    MarketStage.L2_FEASIBLE.value: {
        "code": "L2",
        "name": "L2 可实现机会库",
        "short": "可实现库",
        "desc": "已通过沙箱真机探针断言且单笔实测净毛利为正的可行机会",
    },
    MarketStage.L3_HIGH_VALUE.value: {
        "code": "L3",
        "name": "L3 高价值重点投入",
        "short": "高价值投入",
        "desc": "从可实现库中优选出的高复利机会，已自动生成 openSDD 立项规格书",
    },
    MarketStage.FALSIFIED.value: {
        "code": "OUT",
        "name": "证伪淘汰库",
        "short": "已证伪淘汰",
        "desc": "实测发现成本倒挂、技术阻塞或风控不可行，沉淀根因反哺上游避坑",
    },
}


class ValueTier(str, Enum):
    S = "S"
    A = "A"
    B = "B"
    C = "C"


class SandboxAssertion(BaseModel):
    code: str
    name: str
    passed: bool
    expected: str
    actual: str
    detail: str = ""


class UnitEconomicsLedger(BaseModel):
    unit_name: str
    gross_revenue_yuan: float
    api_compute_cost_yuan: float
    platform_fee_yuan: float
    net_profit_yuan: float
    net_margin_pct: float
    break_even_hint: str = ""
    execution_latency_ms: int = 0


class SandboxExperimentResult(BaseModel):
    experiment_id: str
    fingerprint: str
    track: MonetizationTrack
    probe_name: str
    executed_at: str
    execution_mode: Literal["auto_smoke", "interactive_debug"] = "interactive_debug"
    params: dict[str, Any] = Field(default_factory=dict)
    passed: bool
    feasibility_score: int = Field(ge=0, le=100)
    assertions: list[SandboxAssertion] = Field(default_factory=list)
    ledger: UnitEconomicsLedger
    sample_artifact_title: str
    sample_artifact_type: Literal["html_card", "markdown_report", "code_plan", "storyboard_json"]
    sample_artifact_content: str
    debug_logs: list[str] = Field(default_factory=list)
    failure_root_cause: str = ""
    next_tuning_hint: str = ""


class StageTransitionRecord(BaseModel):
    from_stage: MarketStage
    to_stage: MarketStage
    trigger: Literal["auto_gate1", "auto_gate2", "manual_review", "sandbox_retry", "falsified_reject", "system_init"]
    reason: str
    experiment_id: str = ""
    timestamp: str


class MarketplaceOpportunity(BaseModel):
    fingerprint: str
    track: MonetizationTrack
    track_name: str
    title: str
    tagline: str
    target_platforms: list[str] = Field(default_factory=list)
    stage: MarketStage = MarketStage.L0_CANDIDATE
    stage_label: str = "L0 洞察候选池"
    value_tier: ValueTier = ValueTier.B
    theoretical_roi_score: int = Field(ge=0, le=100)
    empirical_feasibility_score: int | None = None
    composite_value_score: int = Field(ge=0, le=100)
    expected_monthly_revenue: str = ""
    startup_cost: str = ""
    payback_period: str = ""
    gross_margin: str = ""
    difficulty_score: int = 5
    difficulty_level: str = "中等工程化"
    automation_rate: int = 80
    human_checkpoint: str = ""
    tech_stack_required: list[str] = Field(default_factory=list)
    workflow_steps: list[WorkflowStep] = Field(default_factory=list)
    mvp_48h_plan: list[str] = Field(default_factory=list)
    acceptance_and_settlement: str = ""
    risk_warnings: list[str] = Field(default_factory=list)
    reference_links: list[dict[str, str]] = Field(default_factory=list)
    first_seen_at: str = ""
    last_updated_at: str = ""
    report_occurrences: int = 1
    experiment_count: int = 0
    pass_count: int = 0
    fail_count: int = 0
    latest_experiment: SandboxExperimentResult | None = None
    falsified_reason: str = ""
    sdd_spec_draft: str = ""
    transition_history: list[StageTransitionRecord] = Field(default_factory=list)
    bookmarked: bool = False
    user_note: str = ""
    canonical_key: str = ""
    merged_titles: list[str] = Field(default_factory=list)
    sandbox_params_hint: dict[str, Any] = Field(default_factory=dict)
    realized_revenue_yuan: float = 0.0
    realized_cost_yuan: float = 0.0
    realized_net_profit_yuan: float = 0.0
    realized_order_count: int = 0
    realized_attempt_count: int = 0
    realized_health_status: Literal["untested_live", "in_trial", "proven_winner", "stop_loss_warning"] = "untested_live"
    user_journey: EndToEndUserJourney | None = None
    commercial_valuation: CommercialValuationAnalysis | None = None


class SandboxRunRequest(BaseModel):
    fingerprint: str
    params: dict[str, Any] = Field(default_factory=dict)
    auto_transition: bool = True


class StageTransitionRequest(BaseModel):
    target_stage: MarketStage
    reason: str = ""


# ==============================================================================
# FD-005: L3 Turnkey Execution Studio & Commercial Deliverable Package Models
# ==============================================================================


class StudioPricingTier(BaseModel):
    tier_name: str
    price_label: str
    deliverable_scope: str
    target_buyer: str


class StudioArtifactFile(BaseModel):
    path: str
    description: str
    language: str = "markdown"
    content: str


class StudioPackage(BaseModel):
    fingerprint: str
    project_slug: str
    title: str
    track: MonetizationTrack
    track_name: str
    stage: MarketStage
    max_unit_cost_yuan: float
    recommended_pricing_tiers: list[StudioPricingTier] = Field(default_factory=list)
    cold_outreach_script: str
    matched_leads: list[SourceSignal] = Field(default_factory=list)
    files: list[StudioArtifactFile] = Field(default_factory=list)


# ==============================================================================
# FD-006: Live Revenue & Cost Ledger, Idempotent Webhook & Survival Flywheel
# ==============================================================================

LedgerEntryType = Literal["revenue", "cost", "attempt"]
RealizedHealthStatus = Literal["untested_live", "in_trial", "proven_winner", "stop_loss_warning"]


class LedgerEntry(BaseModel):
    entry_id: str
    fingerprint: str
    opportunity_title: str = ""
    track: MonetizationTrack
    entry_type: LedgerEntryType
    amount_yuan: float = Field(default=0.0, ge=0.0)
    units: int = Field(default=1, ge=1)
    channel: str = "manual"
    external_order_id: str = ""
    note: str = ""
    recorded_at: str


class LedgerEntryCreateRequest(BaseModel):
    fingerprint: str
    entry_type: LedgerEntryType
    amount_yuan: float = Field(default=0.0, ge=0.0)
    units: int = Field(default=1, ge=1)
    channel: str = "manual"
    external_order_id: str = ""
    note: str = ""


class SurvivalTargetUpdateRequest(BaseModel):
    monthly_target_yuan: float = Field(ge=100.0, le=10000000.0)


class SurvivalLedgerSummary(BaseModel):
    monthly_target_yuan: float = 15000.0
    current_month: str
    month_revenue_yuan: float = 0.0
    month_cost_yuan: float = 0.0
    month_net_profit_yuan: float = 0.0
    target_progress_pct: float = 0.0
    total_revenue_yuan: float = 0.0
    total_cost_yuan: float = 0.0
    total_net_profit_yuan: float = 0.0
    total_orders: int = 0
    total_attempts: int = 0
    proven_winner_count: int = 0
    stop_loss_warning_count: int = 0
    recent_entries: list[LedgerEntry] = Field(default_factory=list)


# ==============================================================================
# FD-007: Payable Buyer-Lead Conversion CRM & Tailored Outreach Pitch Models
# ==============================================================================


class LeadCrmState(BaseModel):
    lead_id: str
    crm_status: LeadCrmStatus = "new"
    linked_fingerprint: str = ""
    deal_amount_yuan: float = Field(default=0.0, ge=0.0)
    follow_up_note: str = ""
    updated_at: str


class LeadCrmUpdateRequest(BaseModel):
    crm_status: LeadCrmStatus
    linked_fingerprint: str = ""
    deal_amount_yuan: float | None = Field(default=None, ge=0.0)
    follow_up_note: str | None = None


class LeadPitchRequest(BaseModel):
    fingerprint: str
    lead_id: str = ""
    lead_title: str = ""
    lead_summary: str = ""
    lead_url: str = ""
    estimated_payout: str = ""


class TailoredLeadPitch(BaseModel):
    lead_id: str
    fingerprint: str
    subject_line: str
    pitch_body: str
    recommended_tier: str
    recommended_price: str
    deliverable_hook: str
    generated_mode: Literal["llm", "precision_template"] = "precision_template"


class LedgerImportRequest(BaseModel):
    monthly_target_yuan: float | None = Field(default=None, ge=100.0, le=10000000.0)
    entries: list[dict[str, Any]] = Field(default_factory=list)


# ==============================================================================
# FD-009: Single-Scenario First-Order Live Delivery & Proof-Backed Pitch Models
# ==============================================================================


class StudioLiveExecuteRequest(BaseModel):
    target_input: str = Field(min_length=1, max_length=500)
    use_llm: bool = False
    max_cost_yuan: float | None = Field(default=None, ge=0.05, le=200.0)
    custom_params: dict[str, Any] = Field(default_factory=dict)


class StudioLiveExecuteResponse(BaseModel):
    run_id: str
    fingerprint: str
    track: MonetizationTrack
    target_input: str
    artifact_filename: str
    artifact_language: Literal["markdown", "html", "json"] = "markdown"
    deliverable_content: str
    evidence_summary: str
    evidence_items: list[str] = Field(default_factory=list)
    quality_passed: bool = True
    quality_warnings: list[str] = Field(default_factory=list)
    unit_cost_yuan: float = 0.0
    llm_invoked: bool = False
    proof_based_pitch_subject: str
    proof_based_pitch_body: str
    settlement_checklist: list[str] = Field(default_factory=list)


# ==============================================================================
# FD-010: Cloud Delivery Archive & Zero-Gap Monetization Readiness Auditor Models
# ==============================================================================


class CloudDeliveryRecord(BaseModel):
    run_id: str
    fingerprint: str
    opportunity_title: str
    track: MonetizationTrack
    target_input: str
    artifact_filename: str
    artifact_language: Literal["markdown", "html", "json"] = "markdown"
    artifact_rel_path: str
    evidence_summary: str
    llm_invoked: bool = False
    unit_cost_yuan: float = 0.0
    proof_based_pitch_subject: str = ""
    proof_based_pitch_body: str = ""
    generated_at: str


class ReadinessCheckItem(BaseModel):
    code: str
    name: str
    passed: bool
    detail: str


class MonetizationReadinessReport(BaseModel):
    passed: bool
    score: int = Field(ge=0, le=100)
    total_checks: int
    passed_checks: int
    gaps: list[str] = Field(default_factory=list)
    checks: list[ReadinessCheckItem] = Field(default_factory=list)


# ==============================================================================
# FD-011: Post-Delivery Customer Feedback & Continuous Optimization Loop Models
# ==============================================================================

FeedbackType = Literal["positive", "bug_or_noise", "feature_request", "churn_risk"]
FeedbackStatus = Literal["open", "applied"]


class OpportunityFeedbackEntry(BaseModel):
    feedback_id: str
    fingerprint: str
    opportunity_title: str = ""
    track: MonetizationTrack
    customer_source: str = "实盘交付买方"
    feedback_type: FeedbackType = "feature_request"
    content: str = Field(min_length=1, max_length=1000)
    action_item: str = ""
    status: FeedbackStatus = "open"
    created_at: str
    resolved_at: str = ""


class FeedbackCreateRequest(BaseModel):
    fingerprint: str
    customer_source: str = "实盘交付买方"
    feedback_type: FeedbackType = "feature_request"
    content: str = Field(min_length=2, max_length=1000)
    action_item: str = ""


class FeedbackUpdateRequest(BaseModel):
    status: FeedbackStatus | None = None
    action_item: str | None = None


class FeedbackImportRequest(BaseModel):
    feedbacks: list[dict[str, Any]] = Field(default_factory=list)


# ==============================================================================
# FD-013: Scenario 1 Feishu High-Renewal Subscription Beachhead Models (CVI 90)
# ==============================================================================

BeachheadWedgeId = Literal["med_gov_tender", "cross_border_ecom"]


class BeachheadAlertRecord(BaseModel):
    record_key: str
    wedge_id: BeachheadWedgeId
    priority: Literal["P0高优", "P1常规"] = "P0高优"
    signal_tag: str
    title: str
    buyer_or_brand: str
    region_or_price: str
    summary: str
    win_action: str
    source_url: str
    captured_at: str
    # FD-014: Cross-Border E-Commerce War-Room Deep Operational Dimensions
    category: str = ""
    sku_code: str = ""
    stock_detail: str = ""
    current_price_usd: float | None = None
    original_price_usd: float | None = None
    discount_pct: float | None = None
    merchandising_tags: str = ""
    launch_lifecycle: str = ""
    delta_status: str = "🆕 首次建档捕获"
    ad_hijack_keywords: str = ""
    est_commercial_impact: str = ""


class BeachheadWedgeSnapshot(BaseModel):
    wedge_id: BeachheadWedgeId
    wedge_title: str
    wedge_badge: str
    pricing_anchor: str
    target_buyer: str
    patrol_cadence_policy: str = ""
    delta_changed_count: int = 0
    has_material_delta: bool = True
    query_used: str
    live_fetched: bool = True
    records: list[BeachheadAlertRecord] = Field(default_factory=list)
    bitable_records: list[dict[str, Any]] = Field(default_factory=list)
    warroom_bitable_records: list[dict[str, Any]] = Field(default_factory=list)
    bitable_csv: str = ""
    feishu_interactive_card: dict[str, Any] = Field(default_factory=dict)
    vip_sample_markdown: str = ""
    vip_sample_html: str = ""
    idlefish_listing_copy: str = ""
    cold_dm_pitch: str = ""
    day5_renewal_pitch: str = ""


class BeachheadPatrolRequest(BaseModel):
    wedge: str = "all"
    custom_query: str = ""
    allow_network: bool = True
    push_webhook: bool = False
    webhook_url: str = ""


class BeachheadPatrolReport(BaseModel):
    fingerprint: str = "opp_0f180db43a15"
    opportunity_title: str = "飞书/Notion 行业自动化监控系统订阅（高续费双黄金抢滩专线 · CVI 90）"
    generated_at: str
    feishu_schema_fields: list[dict[str, Any]] = Field(default_factory=list)
    cross_border_warroom_schema_fields: list[dict[str, Any]] = Field(default_factory=list)
    wedges: dict[str, BeachheadWedgeSnapshot] = Field(default_factory=dict)


# ==============================================================================
# FD-015: Omnichannel Automation Models (Feishu Living Docx/Bot × IdleFish × XHS)
# ==============================================================================


class BeachheadSourceRegistry(BaseModel):
    updated_at: str = ""
    custom_cross_border_domains: list[str] = Field(default_factory=list)
    custom_med_tender_keywords: list[str] = Field(default_factory=list)
    muted_skus_or_terms: list[str] = Field(default_factory=list)
    living_docx_ids: dict[str, str] = Field(default_factory=dict)
    living_docx_urls: dict[str, str] = Field(default_factory=dict)
    recent_interactions: list[dict[str, Any]] = Field(default_factory=list)


class FeishuOmnichannelPack(BaseModel):
    callback_modes_enabled: list[str] = Field(
        default_factory=lambda: ["cloudflare_worker_serverless", "lark_oapi_ws_long_connection"]
    )
    living_docx_id: str = ""
    living_docx_url: str = ""
    anti_copy_permission_policy: dict[str, Any] = Field(default_factory=dict)
    interactive_card_v2: dict[str, Any] = Field(default_factory=dict)
    cloudflare_worker_js: str = ""
    ws_longconn_command: str = ""
    ws_longconn_python_script: str = ""


class IdleFishOmnichannelPack(BaseModel):
    dual_stage_mode: str = "stage_a_coldstart_plus_stage_b_goofish_api"
    cover_svg_1080: str = ""
    sanitized_title: str = ""
    sanitized_body: str = ""
    removed_violation_terms: list[str] = Field(default_factory=list)
    auto_delivery_card_msg: str = ""
    price_fen: int = 990
    original_price_fen: int = 6990
    goofish_create_payload: dict[str, Any] = Field(default_factory=dict)
    goofish_daily_edit_payload: dict[str, Any] = Field(default_factory=dict)


class XiaohongshuOmnichannelPack(BaseModel):
    shop_opened: bool = False
    publish_modes_enabled: list[str] = Field(
        default_factory=lambda: ["L1_mobile_5s_wakeup_share", "L2_local_residential_cdp_drafter"]
    )
    note_title: str = ""
    note_body: str = ""
    hashtags: list[str] = Field(default_factory=list)
    unopened_shop_safe_cta: str = ""
    anti_ban_passed: bool = True
    cards_3x4_svgs: list[str] = Field(default_factory=list)
    l1_wakeup_deeplink: str = "xhsdiscover://post"
    l2_cdp_drafter_py: str = ""
    ark_spu_create_payload: dict[str, Any] = Field(default_factory=dict)


class WedgeOmnichannelBundle(BaseModel):
    wedge_id: BeachheadWedgeId
    wedge_title: str
    generated_at: str
    feishu: FeishuOmnichannelPack
    idlefish: IdleFishOmnichannelPack
    xiaohongshu: XiaohongshuOmnichannelPack


class OmnichannelDistributionReport(BaseModel):
    fingerprint: str = "opp_0f180db43a15"
    generated_at: str
    source_registry: BeachheadSourceRegistry
    wedges: dict[str, WedgeOmnichannelBundle] = Field(default_factory=dict)


# ==============================================================================
# FD-017: Customer Acquisition Engine (Personas × SEO Matrix × Sniper × Landing)
# ==============================================================================


class BuyerPersonaSegment(BaseModel):
    segment_id: str
    priority_badge: str
    role_title: str
    company_scale_and_region: str
    bleeding_pain_trigger: str
    wrong_tech_keyword: str
    real_buyer_search_keywords: list[str] = Field(default_factory=list)
    fishpond_channels: list[str] = Field(default_factory=list)
    wtp_anchor_and_cycle: str


class SearchInterceptSkuCard(BaseModel):
    sku_id: str
    sku_angle: str
    target_search_keywords: list[str] = Field(default_factory=list)
    sanitized_title: str
    sanitized_body: str
    why_it_converts: str


class CommunityAuthorityPost(BaseModel):
    community_id: str
    community_name: str
    target_audience_density: str
    post_title: str
    post_markdown: str
    pinned_comment_hook: str


class SignalOutboundSniperPack(BaseModel):
    sniper_id: str
    signal_trigger_summary: str
    target_prospect_profile: str
    boolean_search_dorks: list[dict[str, str]] = Field(default_factory=list)
    sniper_subject: str
    sniper_dm_body: str


class ColdStartDayPlan(BaseModel):
    day_label: str
    time_budget: str
    channel_focus: str
    concrete_actions: list[str] = Field(default_factory=list)
    expected_milestone: str


class WedgeAcquisitionPlaybook(BaseModel):
    wedge_id: BeachheadWedgeId
    wedge_title: str
    generated_at: str
    buyer_landing_urls: dict[str, str] = Field(default_factory=dict)
    personas: list[BuyerPersonaSegment] = Field(default_factory=list)
    seo_sku_matrix: list[SearchInterceptSkuCard] = Field(default_factory=list)
    community_posts: list[CommunityAuthorityPost] = Field(default_factory=list)
    outbound_snipers: list[SignalOutboundSniperPack] = Field(default_factory=list)
    seven_day_calendar: list[ColdStartDayPlan] = Field(default_factory=list)
    funnel_projection: dict[str, str] = Field(default_factory=dict)


class CustomerAcquisitionReport(BaseModel):
    fingerprint: str = "opp_0f180db43a15"
    generated_at: str
    public_buyer_landing_base: str
    core_diagnosis_principle: str
    wedges: dict[str, WedgeAcquisitionPlaybook] = Field(default_factory=dict)


# ==============================================================================
# FD-020: Anti-Leak Feishu Cloud Drive Gate, 7-Day TTL Guard & Buyer Preview Cap
# ==============================================================================


class FeishuSubscriberEntry(BaseModel):
    member_key_hash: str
    wedge_id: str
    member_type: str = "openid"
    masked_member_id: str
    masked_name: str = ""
    plan: Literal["trial_7d", "annual_vip"] = "trial_7d"
    status: Literal["active", "expired_revoked", "blacklist_revoked"] = "active"
    first_seen_at: str
    first_seen_epoch: int
    expires_at: str
    expires_epoch: int
    revoked_at: str = ""


class FeishuSubscriberLedger(BaseModel):
    updated_at: str
    trial_days_default: int = 7
    subscribers: list[FeishuSubscriberEntry] = Field(default_factory=list)


class BuyerPreviewWedge(BaseModel):
    wedge_id: BeachheadWedgeId
    wedge_title: str
    total_count: int
    locked_count: int
    records: list[BeachheadAlertRecord] = Field(default_factory=list)


class BuyerPreviewReport(BaseModel):
    fingerprint: str = "opp_0f180db43a15"
    generated_at: str
    note: str = "Public teaser snapshot strictly capped at top 3 records per wedge; full live feed gated in locked Feishu Cloud Drive Bitable."
    wedges: dict[str, BuyerPreviewWedge] = Field(default_factory=dict)




