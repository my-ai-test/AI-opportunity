---
title: "AI 机会雷达（AI Opportunity Radar）端到端用户旅程规格"
type: user-journey-spec
version: "1.0"
status: "approved"
created: "2026-12-16"
product_spec_ref: "SDD/01-specs/PRODUCT_SPEC.md"
---

# 用户旅程规格（User Journey Spec）

> **职责**: 定义超级个体从「发现机会 → 账号注册与资质认证 → 业务载体建置（如飞书多维表格/店铺/悬赏平台）→ 收款通道配置与结算账期管理 → 获客破冰与真机交付 → 售中售后客户反馈采集 → 持续产品优化与复利扩品」的跨模块端到端全生命周期用户旅程。
> **命名约定**: 统一采用 `UJ-{BC缩写}-{NN}-{A|B|C|D}` 可读格式（`ONB` 准入与基建、`DLV` 获客交付与结算、`FBK` 反馈与进化治理）。

---

## 一、端到端活动脊梁与角色 × 活动矩阵

### 1.1 八段式商业变现活动脊梁
```text
机会洞察立项 → 账号注册建空 → 资质认证准入 → 业务载体初始化 → 收款配置绑定 → 获客交付验收 → 客户反馈回收 → 迭代优化续费
```

### 1.2 角色 × 活动矩阵

| 活动脊梁节点 | 超级个体运营者 (Operator) | 目标买方客户 (Buyer) | 第三方平台与支付网关 (Platform/PSP) | 多 Agent 雷达与工坊 (System) |
|---|---|---|---|---|
| 1. 机会洞察与端到端旅程拆解 | ✅ 审阅 7 阶旅程准备度 | ❌ | ❌ | ✅ 主路径（生成 7 阶端到端旅程） |
| 2. 平台账号注册与工作空间开通 | ✅ 主路径 | ❌ | ✅ 开通账号/空间/机器人权限 | ✅ 提供分平台注册清单与入口 |
| 3. 实名/资质/税务认证与冷启动绕行 | ✅ 主路径 / 异常绕行 | ❌ | ✅ KYC / 保证金 / W-8BEN 审核 | ✅ 识别准入门槛与零执照替代路径 |
| 4. 交付载体建置（如飞书多维表建表） | ✅ 主路径 | ❌ | ✅ 托管多维表格 / 商品卡 / 仓库 | ✅ 生成建表 Schema 与直连同步脚本 |
| 5. 收款渠道绑定与结算周期对齐 | ✅ 主路径 | ❌ | ✅ 担保托管 / 订阅扣款 / T+N 放款 | ✅ 标注收款方式、触发条件与到账账期 |
| 6. 实单获客破冰、真机交付与验收 | ✅ 主路径 | ✅ 验看前置样稿并确认验收 | ✅ PR 合并 / 订单确认收货 | ✅ 生成真机成品、破冰信并记入账本 |
| 7. 售中售后客户反馈（Feedback）采集 | ✅ 记录/处理反馈 | ✅ 提交有用/误报/新需求反馈 | ✅ 承载评价/追评/Issue 评论 | ✅ 归档结构化反馈与风险预警 |
| 8. 产品改进优化、续费留存与扩品反哺 | ✅ 应用优化项并推进 Upsell | ✅ 续费或升级企业定制档 | ❌ | ✅ 将高频反馈注入 Agent 2 持续进化 |

---

## 二、用户旅程总览

| UJ 编号 | 旅程名称 | 类型 | 主要角色 | 关键 FD | 优先级 | 版本 |
|---|---|---|---|---|---|---|
| `UJ-ONB-01-A` | 专案前置开户、认证准入、飞书等载体建置与收款绑定（主路径） | A 主路径 | Operator、Platform/PSP、System | FD-005, FD-011 | P0 | v1.0 |
| `UJ-ONB-02-B` | 平台资质/营业执照/跨境收款受阻时的零门槛冷启动恢复（失败恢复） | B 失败恢复 | Operator、Platform/PSP、System | FD-001, FD-011 | P0 | v1.0 |
| `UJ-DLV-01-A` | 买单线索破冰、真机交付、验收放款与 T+N 实盘入账（主路径） | A 主路径 | Operator、Buyer、Platform/PSP、System | FD-006, FD-007, FD-009, FD-010, FD-011 | P0 | v1.0 |
| `UJ-DLV-02-C` | 每日经营早报、云端 DeepSeek 成品就绪与试阅到期续费提醒（通知驱动） | C 通知驱动 | System、Operator、Buyer | FD-004, FD-008, FD-010, FD-011 | P0 | v1.0 |
| `UJ-FBK-01-D` | 售后客户 Feedback 采集、改进项落地与反哺 Agent 2 进化（治理闭环） | D 治理管理 | Buyer、Operator、System | FD-006, FD-010, FD-011 | P0 | v1.0 |

---

## 三、分场景多角色端到端序列图

### `UJ-ONB-01-A`: 专案前置开户、认证准入、飞书等载体建置与收款绑定（主路径）

**参与角色**: 超级个体运营者 (`Operator`)、多 Agent 雷达与工坊 (`System`)、第三方平台与支付网关 (`Platform`)
**关键 FD**: `FD-005`、`FD-011`
**场景描述**: 运营者选中某条机会（如飞书/Notion 行业自动化监控订阅）后，按 7 阶端到端用户旅程一次性完成账号注册、认证核验、飞书多维表格建表与机器人配置，以及收款方式绑定。

```mermaid
sequenceDiagram
    actor Op as 超级个体运营者
    participant Sys as 机会雷达与投产工坊
    participant Plat as 目标业务平台(飞书/小红书/Algora)
    participant PSP as 收款与托管通道(闲鱼/知星/Stripe)

    Op->>Sys: 打开专案「7阶端到端用户旅程地图」与投产包
    Sys-->>Op: 展示分阶段清单(账号注册/认证要求/载体Schema/收款与T+N账期)

    Op->>Plat: 1. 注册账号并创建工作空间(如飞书免费团队版+自建应用/群机器人)
    Plat-->>Op: 返回 Webhook URL 或 App ID/Secret

    Op->>Plat: 2. 提交实名/创作者认证或应用权限申请(如 bitable:app 读写权限)
    alt 认证即时或审核通过
        Plat-->>Op: 激活正式发布/API写入权限
    else 需企业资质或等待期较长
        Sys-->>Op: 提示启用冷启动绕行方案(如先用飞书群Webhook+公开只读视图交付)
    end

    Op->>Sys: 3. 下载并执行投产包载体初始化(如按 feishu_bitable_schema 建表)
    Sys->>Plat: 初始化标准字段(异动标题/级别/摘要/来源URL/去重键/客户反馈状态)
    Plat-->>Op: 多维表格与实时更新管线就绪

    Op->>PSP: 4. 配置收款方式与自动发货/订阅规则(¥9.9试阅 / ¥299年费)
    PSP-->>Op: 收款链接/商品卡就绪(明确结算触发点与 T+0/T+7/Net-30 账期)
    Op->>Sys: 在旅程准备度清单勾选「开户/认证/载体/收款」就绪
```

---

### `UJ-ONB-02-B`: 平台资质/营业执照/跨境收款受阻时的零门槛冷启动恢复（失败恢复）

**参与角色**: 超级个体运营者 (`Operator`)、第三方平台 (`Platform`)、多 Agent 雷达与工坊 (`System`)
**关键 FD**: `FD-001`、`FD-011`
**场景描述**: 当目标平台要求个体工商户执照、高粉丝等级、软著备案或境外银行卡导致个人无法立即开户收款时，按旅程预置的 `blocker_and_fallback` 切换零门槛替代通道完成冷启动验证。

```mermaid
sequenceDiagram
    actor Op as 超级个体运营者
    participant Plat as 高门槛平台(如千帆企业店/微信小游戏/Stripe直连)
    participant Sys as 机会雷达与投产工坊
    participant Alt as 零门槛替代通道(闲鱼担保/小报童/Algora PayPal/itch.io)

    Op->>Plat: 尝试开通商户或收款权限
    Plat-->>Op: 驳回或挂起(缺少营业执照/粉丝未满1000/缺少软著)
    Op->>Sys: 查看该专案旅程第2/4阶「阻塞兜底与冷启动绕行方案」
    Sys-->>Op: 给出合规个人替代路径与迁移阈值

    alt 切换零门槛个人通道成功
        Op->>Alt: 开通个人实名担保收款/海外联盟PayPal/免备案渠道先跑首单
        Alt-->>Op: 首单收款通道立即可用(待月净利达标后再补办执照迁回主站)
    else 所有合规个人通道均不可行且成本倒挂
        Op->>Sys: 将专案打入 FALSIFIED 证伪淘汰库并记录阻塞根因
        Sys-->>Op: 写入避坑记忆库，后续 Agent 2 自动规避同类无资质死路
    end
```

---

### `UJ-DLV-01-A`: 买单线索破冰、真机交付、验收放款与 T+N 实盘入账（主路径）

**参与角色**: 超级个体运营者 (`Operator`)、目标买方客户 (`Buyer`)、多 Agent 雷达与工坊 (`System`)、支付/托管平台 (`PSP`)
**关键 FD**: `FD-006`、`FD-007`、`FD-009`、`FD-010`、`FD-011`
**场景描述**: 运营者从精筛买单线索切入，用真机交付台产出前置样稿（或飞书 7 天试阅样刊）零阻力破冰，买方验收付款后按平台结算账期回款并自动记入实盘生存账本。

```mermaid
sequenceDiagram
    actor Op as 超级个体运营者
    participant Sys as 工坊真机交付台 & CRM
    actor Buyer as 目标买方客户
    participant PSP as 担保交易/订阅/悬赏托管平台

    Op->>Sys: 选取高可抢度实单线索并运行真机交付(本地或云端DeepSeek)
    Sys-->>Op: 产出客户专属样稿(补丁包/视觉套卡/飞书监控样刊) + 带证据破冰信
    Op->>Buyer: 投递前置验证样稿与阶梯报价(如 ¥9.9 试阅 / ¥299 年费 / PR草稿)
    Op->>Sys: 将线索 CRM 状态推进至「已破冰/议价中」

    alt 买方认可样稿并下单/托管赏金
        Buyer->>PSP: 支付体验款/年费或确认里程碑托管
        Op->>Buyer: 开通正式交付载体权限(如拉入飞书实时多维表格/提交完整PR/发修复包)
        Buyer->>PSP: 验收通过确认收货 / Merge PR 触发放款
        PSP-->>Op: 按约定账期结算到账(闲鱼T+0 / 知识星球T+3~7 / Algora 3-7工作日)
        Op->>Sys: 标记线索「已成交入账(won)」
        Sys-->>Op: 幂等写入实盘营收账本，刷新 ¥15,000/月生存进度与专案赢家评分
    else 买方未回复或提出异议
        Buyer-->>Op: 反馈价格偏高或监控源不匹配
        Op->>Sys: 在客户反馈台记录异议原因，调整切口或归档线索
    end
```

---

### `UJ-DLV-02-C`: 每日经营早报、云端 DeepSeek 成品就绪与试阅到期续费提醒（通知驱动）

**参与角色**: 多 Agent 雷达与云端工作流 (`System`)、超级个体运营者 (`Operator`)、目标买方客户 (`Buyer`)
**关键 FD**: `FD-004`、`FD-008`、`FD-010`、`FD-011`
**场景描述**: 云端定时与按需工作流通过邮件/IM 推送经营记分牌、高可抢度实单以及云端真机交付成品，同时投产脚本通过增量 Webhook 向订阅买方持续推送高信噪比异动。

```mermaid
sequenceDiagram
    participant Cron as GitHub Actions / 定时管线
    participant Sys as 多Agent引擎与推送中心
    actor Op as 超级个体运营者(手机端)
    actor Buyer as 订阅买方客户(飞书/企微)

    Cron->>Sys: 每日 08:30 触发双 Agent 扫描 + Gate1/Gate2 评估
    Sys-->>Op: 发送含「月度生存记分牌 + 6赛道纯净实单 + L3旗舰」的邮件/微信早报

    alt 运营者在手机端触发云端 DeepSeek 真机交付
        Op->>Cron: 运行 execute_delivery.yml 输入客户目标
        Cron->>Sys: 无跨域探测 + DeepSeek 精修合成交付成品
        Sys-->>Op: 成品回写看板 deliveries 库并直发 QQ 邮箱，开信即复制破冰
    else 存量订阅专案日常增量巡检
        Cron->>Sys: 运行 pipeline_runner.py --push-webhook (seen_state 增量去重)
        Sys-->>Buyer: 飞书机器人/多维表格实时推送新增异动卡片(附底部一键反馈入口)
    end
```

---

### `UJ-FBK-01-D`: 售后客户 Feedback 采集、改进项落地与反哺 Agent 2 进化（治理闭环）

**参与角色**: 目标买方客户 (`Buyer`)、超级个体运营者 (`Operator`)、多 Agent 雷达与工坊 (`System`)
**关键 FD**: `FD-006`、`FD-010`、`FD-011`
**场景描述**: 交付上线后持续采集买方的真实使用反馈（噪音误报、新增监控源诉求、验收修改意见、好评续费信号），转化为具体优化动作并在下一轮跑批时反哺 `Agent 2` 实现方案自我进化。

```mermaid
sequenceDiagram
    actor Buyer as 目标买方客户
    actor Op as 超级个体运营者
    participant Sys as 工坊反馈迭代台 & Agent 2

    Buyer->>Op: 提交售后反馈(如飞书卡片点「误报噪音」/ 要求增加某竞品源 / 追评好评)
    Op->>Sys: 在专案「客户反馈与优化迭代台」录入反馈类型、原话与派生改进点(Action Item)
    Sys-->>Op: 持久化至 feedbacks 库并汇总专案满意度/高频痛点标签

    alt 反馈属于规则/交付质量问题(bug_or_noise / churn_risk)
        Op->>Sys: 按改进项更新过滤黑名单、Prompt 或交付检查项，标记改进项「已落地(applied)」
        Sys-->>Buyer: 推送优化后结果，降低退订率并挽留续费
    else 反馈属于高价值扩展诉求(feature_request / positive)
        Op->>Buyer: 提供高阶定制档报价(如 ¥1,980/年私有源监控)实现老客扩品增收
        Sys->>Sys: 次日跑批将真实客户反馈摘要注入 Agent 2 提示词上下文
        Sys-->>Op: Agent 2 基于真实买方反馈进化存量专案 SOP 或孵化新细分现金牛机会
    end
```

---

## 四、UJ 完备性八项自检表

| 检查项 | 结果 | 说明 |
|---|---|---|
| 1. 每个活动脊梁节点都有至少一个 UJ | ✅ | 8 个脊梁节点完整映射至 `UJ-ONB-01-A`、`UJ-ONB-02-B`、`UJ-DLV-01-A`、`UJ-DLV-02-C`、`UJ-FBK-01-D` |
| 2. 每个 UJ 含 `>= 1` 个 `alt/else` 分支 | ✅ | 5 条 UJ 序列图均包含显式 `alt ... else ... end` 业务分支 |
| 3. A / B / C / D 四类 UJ 都有覆盖 | ✅ | A 主路径（2 条）、B 失败恢复（1 条）、C 通知驱动（1 条）、D 治理闭环（1 条） |
| 4. 每个 UJ 有 Mermaid `sequenceDiagram` | ✅ | 5 条 UJ 均配备完整多角色 `sequenceDiagram` |
| 5. UJ 使用业务域缩写命名（非 FD 命名） | ✅ | 统一采用 `UJ-{ONB|DLV|FBK}-{NN}-{A|B|C|D}` |
| 6. 所有参与角色在至少一个 UJ 中出现 | ✅ | `Operator`、`Buyer`、`Platform/PSP`、`System` 四大角色全覆盖 |
| 7. UJ 不包含底层字段/错误码实现细节 | ✅ | 聚焦跨角色端到端业务流转与决策分支 |
| 8. 关键 FD 与 UJ 双向链接 | ✅ | 总览表与 `FD-011` 规格书双向引用 |

---

## 五、变更记录

| 版本 | 日期 | 变更内容 |
|---|---|---|
| 1.0 | 2026-12-16 | 初始正式版：补齐覆盖开户、认证、载体建置（含飞书多维表）、收款与到账账期、交付验收、客户 Feedback 回收及持续改进优化的全生命周期端到端用户旅程 |
