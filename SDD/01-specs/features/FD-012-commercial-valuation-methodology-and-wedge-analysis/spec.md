---
title: "五维权威商业价值评估方法论、黄金垂域抢滩选型与同向成败案例对标引擎"
type: feature-spec
id: "FD-012"
status: "approved"
priority: "P0"
created: "2026-12-16"
author: "AI Opportunity Radar"
depends_on: ["FD-001", "FD-010", "FD-011"]
required_by: []
layer: "A"
mvp: true
release: "v2.7"
product_spec_ref: "SDD/01-specs/PRODUCT_SPEC.md v2.0"
user_journey_ref: "SDD/01-specs/USER_JOURNEY_SPEC.md v1.0"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# FD-012: 五维权威商业价值评估方法论、黄金垂域抢滩选型与同向成败案例对标引擎

## 1. 背景与核心问题诊断

同一个 AI 变现方向（如「飞书/Notion 行业自动化监控」或「短视频代码化生成」）并非单一市场，实际商业竞争中往往同时存在大量参与者，其中泛化切入者普遍失败、精准切入高价值业务场景者持续盈利。此前系统缺少基于成熟商业方法论的**垂域切口选型与量化价值判断机制**，未系统回答：
1. **选什么垂域赛道 & 为什么选它**（成功案例做对了什么、失败反例踩了什么坑）？
2. **目标买单用户是谁 & 痛点紧迫度有多高**（是真刚需止痛药还是免费维他命）？
3. **目标用户量到底有多大**（自下而上可计数的真实客群基数 SAM 与个体 12 个月可触达成交盘 SOM）？
4. **在该平台目标用户接触到信息的几率是多少 & 画像与渠道是否匹配**（曝光/触达率 → 点击/回复率 → 首单付费率漏斗）？
5. **用户是否愿意掏钱付费购买**（绑定增收/替人/合规哪项硬预算，价值价格比倍数是多少）？

## 2. 采纳的五大权威商业评估方法论体系

系统引入并融合全球商业实践验证的五大权威方法论，形成统一的 **`CommercialValuationAnalysis`（商业价值与抢滩切口五维研判模型）**：

1. **MIT 严谨创业抢滩市场八准则 + 跨越鸿沟保龄球瓶战略**（Bill Aulet, *Disciplined Entrepreneurship* Step 1–5; Geoffrey Moore, *Crossing the Chasm*）：
   - 拒绝泛化水平方向，锁定预算充足、痛点迫切、无巨头死守、个体可交付完整产品（*Whole Product*）且可向相邻垂域延展的**唯一黄金抢滩垂域（Winning Beachhead Wedge）**，并强制对标**同方向成功标杆案例（Success Archetype） vs 失败反面教材（Failure Anti-Pattern）**。
2. **JTBD 待办任务与 Ulwick 结果驱动创新机会算法（ODI）**（Clayton Christensen & Tony Ulwick, *Outcome-Driven Innovation*, HBR）：
   - 精确定义买单决策人（DMU Persona）与核心待办任务，按标准公式计算未被满足刚需度：
     $$\text{ODI Score} = \text{Importance} + \max(\text{Importance} - \text{Satisfaction}, 0) \in [0, 20]$$
     其中 $>12.0$ 为高度未满足刚需黄金区，$10.0\sim 12.0$ 为局部改良区，$<10.0$ 为过度服务伪需求红海。
3. **自下而上市场容量测算法（Bottom-Up TAM / SAM / SOM）**（MIT Step 4 & Sequoia / YC Bottom-Up Sizing）：
   - 严禁空洞宏观数字，按可核验的目标企业/卖家/创作者实体数 × 年客单价（ACV）测算垂域可服务总量（`SAM`）与超级个体 12 个月单渠道可触达成交盘（`SOM`）。
4. **Reforge 四重匹配增长与渠道触达漏斗模型**（Brian Balfour, *Four Fits Framework*: Market-Product / Product-Channel / Channel-Model / Model-Market Fit）：
   - 评估目标买单画像与所选平台的聚集匹配度（`persona_channel_fit_score` 0–100），并给出该平台真实信息接触与转化概率漏斗（**精准触达/自然曝光率 → 有效点击/私信回复率 → 试阅/首单付费转化率 → 每百次触达成单期望**），核验 `ARPU > CAC` 经济成立性。
5. **Simon-Kucher 价值前置变现与付费意愿（WTP）10 倍锚点法**（Madhavan Ramanujam, *Monetizing Innovation*）：
   - 判定场景是否绑定三大硬预算之一（直接增收抢单 / 硬性人工替代 / 合规罚金与封店规避），核算客户替代方案成本与 **价值价格比（Value-to-Price Multiplier，目标 $\ge 5\times$）**，输出付费意愿评分（`wtp_score` 0–100）与综合商业可行性指数（`cvi_score` 0–100）及战略裁决（`主力抢滩直投` / `精准小切口试单` / `需收缩换道转型`）。

---

## 3. 验收标准（Acceptance Criteria）

### AC-FD012-001: 五维权威商业价值研判模型与全量存量/新增机会深度覆盖 [类型: 领域模型与 Agent 2 研判] [状态: TODO]
WHEN 系统加载存量研报/机会市场快照、运行 `Agent 2` 生成新机会或晋升 `L3` 生成 `openSDD` 规格书
THE SYSTEM SHALL 为每一个 `MonetizationOpportunity` 与 `MarketplaceOpportunity` 构建完整的 `CommercialValuationAnalysis`（`commercial_valuation`），包含所应用的五大权威方法论栈、黄金细分垂域切口（`winning_vertical_wedge`）、选型论证（`why_this_wedge_wins`）、同方向成功案例与失败反例对标（`success_case_archetype` / `failure_anti_pattern`）、目标买单决策人画像与 JTBD、Ulwick `ODI` 刚需分（`odi_importance_score` / `odi_satisfaction_score` / `odi_opportunity_score`）、自下而上用户量与市场容量（`sam_user_volume` / `som_12m_target`）、画像-平台匹配度与信息接触转化漏斗几率（`channel_persona_fit` / `reach_and_conversion_funnel` / `channel_fit_score`）、Simon-Kucher 付费意愿与价值锚点（`willingness_to_pay_analysis` / `value_anchor_Comparison` / `wtp_score`）以及综合商业价值指数（`cvi_score`）与战略裁决（`strategic_verdict`）。

### AC-FD012-002: 9 文件投产工程包商业价值研判书与双模前端五维记分牌展示 [类型: 工坊交付与双模 UI] [状态: TODO]
WHEN 用户在 FastAPI 在线模式或 GitHub Pages 纯静态离线模式下浏览机会市场卡片、打开机会详情抽屉或进入投产工坊（Execution Studio）
THE SYSTEM SHALL：
1. 在机会市场卡片醒目展示该专案的「🎯 黄金抢滩垂域切口」标签与 `CVI` 商业可行性指数/裁决；
2. 在机会详情抽屉与投产工坊 `#studio-valuation-panel` 完整渲染五维权威商业价值记分牌（含 `ODI` 刚需分、平台画像匹配分、`WTP` 付费意愿分、成功 vs 失败案例红绿对照卡、目标客群容量与平台触达转化漏斗概率）；
3. 将双模 `.zip` 商业投产工程包升级为 **9 份标准文件**，新增 `commercial_wedge_valuation.md` 独立商业切口选型与获客定价研判报告。

### AC-FD012-003: 十维端到端严格审计器（`CHK_COMMERCIAL_VALUATION`）与纯静态移动端零溢出收敛 [类型: 质量门禁] [状态: TODO]
WHEN 执行 `python3 -m backend.cli audit --strict` 或在 `375x812` 纯静态移动端视口运行看板
THE SYSTEM SHALL 通过包含第 10 项不变量 `CHK_COMMERCIAL_VALUATION` 在内的全部 10 项硬审计（核验 `latest.json` 与 `marketplace.json` 全部机会 100% 具备完整非空五维商业研判、`ODI` 公式一致性、9 文件投产包契约及 `L3` 规格书商业研判章节，`score == 100, passed_checks == 10, gaps == []`）；若任意快照机会缺失 `commercial_valuation`，`audit --strict` MUST 返回非零退出码（`1`）。
