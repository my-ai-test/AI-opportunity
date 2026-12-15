# FD-003 测试场景设计计划（Test Design Plan）

- **关联规格**：`SDD/01-specs/features/FD-003-opportunity-dedup-and-evolution/spec.md`
- **测试文件**：`tests/test_opportunity_dedup_and_evolution.py`
- **执行命令**：`python3 -B -m pytest -v`

## 1. 六层模型场景推导

| 场景编号 | 绑定 AC | 覆盖层次 | 前置条件 / 输入 | 预期业务结果（断言依据） |
|---|---|---|---|---|
| T-FD003-01 | `AC-FD003-001` | L1 等价类 + L4 状态保护 | 存量市场已有 L2 级机会「飞书/Notion 行业自动化监控系统订阅（竞品/舆情/招聘/价格监控）」（含通过实验），新一期研报输入「飞书/Notion 行业自动化监控订阅系统」 | 不新增冗余卡片（总数仍为 1）；主档案保持 `L2_FEASIBLE` 与既有沙箱通过证据；`report_occurrences == 2`；`merged_titles` 收录新变体标题；输入 `MonetizationOpportunity.fingerprint` 被重写为主档案指纹 |
| T-FD003-02 | `AC-FD003-001` | L2 边界值 + L3 决策表 | 同属 `video_generation` 赛道，同时输入「跨境商品短视频代码化混剪与多语种 A/B 投放素材管线」「跨境多语种商品混剪带货视频矩阵（TikTok Shop / Amazon 站外引流）」与异构切口「代码化 AI 无脸知识/小说推文视频工厂」；以及同属 `social_content_matrix` 但业务切口迥异的「小红书宠物拟人定制头像接单工坊」 | 两条跨境商品混剪机会自动归并为 1 条，小说推文漫剧机会与宠物头像工坊保持独立建档（零误合并） |
| T-FD003-03 | `AC-FD003-002` | L1 等价类 + L6 证伪变体拦截 | Mock LLM 验证 `MonetizationResearchAgent.research` 接收 `existing_inventory` 与 `falsified_memory`：Prompt 注入存量账本且无硬编码锚定标题；返回含已证伪机会语义变体、显式 `matched_fingerprint` 及 `sandbox_params_hint` 的候选列表 | 已证伪机会的换词变体被自动过滤剔除；`matched_fingerprint` 与 `sandbox_params_hint` 完整保留并映射至 `MonetizationOpportunity` |
| T-FD003-04 | `AC-FD003-003` | L1 等价类 + L2/L6 异常容错 | 同属 `micro_saas_arbitrage` 的两个细分机会分别携带 `{"annual_price_yuan": 599, "paid_subscribers": 20}` 与 `{"annual_price_yuan": 199, "unknown_hack": "drop", "paid_subscribers": "invalid_num"}` 运行沙箱探针，再用 `custom_params` 手动覆盖 | 合法提示参数生效并产出差异化 MRR 净利账本；未知键与非法数字文本被安全忽略并回退至预设默认值；手动 `custom_params` 优先级高于 `sandbox_params_hint` |
| T-FD003-05 | `AC-FD003-004` | L1/L4 幂等归并 + UI 契约 | 数据库中预先存在历史遗留的同源重复记录（L0 + L2），调用 `POST /api/marketplace/compact` 连续两次，并检查静态快照 `frontend/data/marketplace.json` 及前端 `app.js` 渲染契约 | 首次调用 `merged_count >= 1`、保留更高阶段 `L2_FEASIBLE` 且清理冗余记录；第二次调用 `merged_count == 0`（严格幂等）；线上 `frontend/data/marketplace.json` 中不存在同源重复飞书/小红书机会，且 `app.js` 包含 `跨期印证` 与 `merged_titles` 展示逻辑 |
