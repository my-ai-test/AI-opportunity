# FD-016 测试设计计划：QQ 邮箱 RFC5322 防拦截投递、双档错峰早报看门狗与巡检异动邮件联动

## 1. 测试设计原则
严格围绕 `FD-016` 的 `AC-FD016-001` ~ `AC-FD016-003` 设计自动化验收测试，通过完整 Mock SMTP 会话工厂验证 RFC 5322 信头（`Date`、`Message-ID`、`From`、`To`）、`text/plain` + `text/html` 双层 MIME、纯数字 QQ 号自动归一化、单收件人拒收隔离与 `465 -> 587` 端口容灾降级，并验证 `--skip-if-sent-today` 幂等看门狗、`cli notify --latest` 秒级补发、`beachhead patrol --notify-on-delta` 与 12 维 `--strict` 审计门禁。

## 2. AC 到测试用例映射矩阵

| 测试用例函数 | 绑定 AC | 核心业务断言 |
|---|---|---|
| `test_ac_fd016_001_qq_smtp_rfc5322_headers_plain_fallback_partial_refusal_and_587_failover` | `AC-FD016-001` | 1) 验证纯数字 QQ 号 `SMTP_USERNAME="82123456"` 在 `smtp.qq.com` 下自动规范化为 `82123456@qq.com` 且强制 `From` 地址一致；<br>2) 解析发出的原始 MIME 报文，断言包含 `Date`、`Message-ID`、`text/plain` 与 `text/html` 双分片及独立 `To` 头；<br>3) 模拟 3 个收件人中 1 个被 `sendmail` 返回 `refused` 拒收，断言其余 2 个仍成功投递且回执准确记录部分成功与失败原因；模拟 `465` SSL 连接超时时自动切换 `587` STARTTLS 投递成功。 |
| `test_ac_fd016_002_dual_slot_watchdog_skip_if_sent_today_and_cli_notify_resend` | `AC-FD016-002` | 1) 验证 `has_report_been_sent_today`：当 `latest.json` 为当日北京时间且含 `status=="sent"` 时，`backend.cli run --skip-if-sent-today` 2 秒内幂等跳过且返回 `skipped: true`；当上次邮件 `status=="error"` 或日期为昨日时则放行重跑/补发；<br>2) 验证 `backend.cli notify --latest --strict` 可在不重跑 LLM 的前提下秒级重发最新一期早报并刷新 `latest.json` 的 `notification_results`，无有效通道时 `--strict` 以非零退出码告警。 |
| `test_ac_fd016_003_beachhead_patrol_delta_email_alert_and_workflow_audit_gate` | `AC-FD016-003` | 1) 验证 `backend.cli beachhead patrol --notify-on-delta` 在检测到实质异动时自动调用 `NotificationDispatcher` 发送异动邮件，在 `--only-on-change` 且无实质异动时静默不发；<br>2) 验证 `ai_opportunity_radar.yml` 双档非零点定时（避开 `00:xx UTC`）+ `resend_only`、`feishu_beachhead_patrol.yml` 邮件环境变量与 `python3 -B -m backend.cli audit --strict` 12/12 满分通过。 |
