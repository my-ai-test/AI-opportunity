---
title: "AI 机会雷达产品全景规格"
type: spec
scope: product
version: "2.0"
status: "approved"
created: "2026-12-15"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# 产品规格（PRODUCT_SPEC v2.0）

## 1. 产品定位

AI 机会雷达（AI Opportunity Radar）是一套面向超级个体与技术创业者的 **「AI 技术洞察 → 变现假设生成 → 沙箱真机实验调试 → 机会市场分层流转 → SDD 立项孵化」** 全链路闭环系统。

## 2. 核心智能体与子系统职责

| 模块 | 代码模块 | 核心职责 |
|------|----------|----------|
| 多源信号采集器 | `backend/collectors/` | 并发采集 HuggingFace、ArXiv、GitHub 热门工程、HN 产品动态及 GitHub 实时开源悬赏单 |
| Agent 1：技术洞察 | `backend/agents/tech_insight_agent.py` | 按 L1-L5 五层技术栈与 S/A/B 三级机会度拆解突破点，向下游输出新解锁自动化能力 |
| Agent 2：变现研究 | `backend/agents/monetization_agent.py` | 结合解锁能力与证伪避坑记忆库，研究六大变现赛道 ROI、难度与 48h 闭环 SOP |
| Agent 3：沙箱验证引擎 | `backend/sandbox/` | 对六大变现赛道执行参数化真机验证探针（产出真实样稿、实测耗时成本、毛利账本与成败断言） |
| 机会市场与状态机 | `backend/marketplace/` | 管理机会在 `L0 候选 -> L1 沙箱 -> L2 可实现 -> L3 高价值` 与 `证伪淘汰库` 间的门禁流转及 SDD 立项草案导出 |
| 多通道推送与双端看板 | `backend/notifiers/` & `frontend/` | HTML 邮件 + 微信生态推送 + 高 ROI 提醒 + 移动端优先 PWA 双模式看板 |

## 3. 机会市场分层分级漏斗定义

1. **`L0_CANDIDATE`（L0 洞察候选池）**：Agent 2 新发现或尚未经过沙箱实测的机会假设。
2. **`L1_SANDBOX`（L1 沙箱实验调试中）**：已进入沙箱调试台，正在调整参数或首次实验未达标需调优重试的机会。
3. **`L2_FEASIBLE`（L2 可实现机会库）**：**硬门禁晋升**——必须至少拥有一次 `passed=true`、实测可行性评分 `>= 70` 且单笔实测净毛利率 `> 0%` 的沙箱实验证据。
4. **`L3_HIGH_VALUE`（L3 高价值重点投入）**：从 `L2_FEASIBLE` 中筛选出的高价值（综合价值分达标或人工确认立项）机会，自动生成 `openSDD` Feature Spec 立项规格草案。
5. **`FALSIFIED`（证伪淘汰库）**：经沙箱实测证伪（成本倒挂、缺乏客观测试验收条件、风控不可行）或人工驳回淘汰的机会，沉淀 `falsified_reason` 反哺 Agent 2。
