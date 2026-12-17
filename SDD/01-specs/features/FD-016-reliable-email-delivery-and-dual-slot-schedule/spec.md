# FD-016 规格说明书：QQ 邮箱 RFC5322 防静默拦截投递、非零点双档错峰早报看门狗与巡检异动邮件联动引擎

## 1. 故障根因复盘（为什么未收到邮件通知）
经对 GitHub Actions 运行记录、工作流环境变量与 `smtp.qq.com` 投递链路的端到端取证，定位出三层叠加根因：
1. **GitHub Actions `00:xx UTC` 全球零点定时任务排队拥堵/丢调**：
   - `.github/workflows/ai_opportunity_radar.yml` 原定 `17 0 * * *`（`00:17 UTC` = 北京时间 `08:17`），正处 GitHub Actions 全球每日 `00:00~00:45 UTC` 最大负载洪峰（同仓 `feishu_beachhead_patrol.yml` 即便在非高峰 `19:47 UTC` 也被排队延迟 39 分钟至 `20:26:48 UTC` 才启动，而 `23:47 UTC` 与 `00:17 UTC` 班次截至北京时间 `08:30` 仍卡在队列未触发甚至被丢调）。单点定时且紧贴 `08:17` 导致 `08:30` 前无缓冲冗余。
2. **海外 CI 机房 IP 直连 `smtp.qq.com` 缺少 RFC 5322/2047 标准信头与纯文本层，且吞没部分拒收**：
   - 原 `NotificationDispatcher._send_smtp` 未设置 `Date`、`Message-ID` 标准信头，`MIMEMultipart("alternative")` 仅挂载大体积 `text/html` 而缺失 `text/plain` 纯文本回退层，且未兼容纯数字 QQ 号 `SMTP_USERNAME` 自动补齐 `@qq.com` 与 `From == login_user` 强一致校验，极易在海外 Azure Runner IP 发往 `@qq.com` / `@vip.qq.com` 时被腾讯反垃圾在 `250 OK` 后静默丢弃或收入垃圾箱；
   - 同时 `smtplib.sendmail()` 在部分收件人被拒收时仅返回 `refused` 字典而不抛异常，原逻辑未逐个收件人校验 `refused` 且未在 CLI 日志中打印通道回执。
3. **每 4 小时场景 1 巡检工作流（`feishu_beachhead_patrol.yml`）捕获实质新异动时未联动邮件通知**：
   - 今晨 `04:27 CST`（Run `#49896938182`）自动巡检已抓获 `med_gov_tender` 2 条实质异动（`has_material_delta: true`），但该工作流未挂载 `EMAIL_*` / `SMTP_*` 环境变量且 `beachhead patrol` 未对接 `NotificationDispatcher`，导致有价值异动仅更新了网页看板而未发邮件提醒。

## 2. 验收标准（EARS 规范）

### AC-FD016-001：QQ 邮箱 RFC 5322/2047 合规防拦截 MIME 构建、逐收件人独立投递与 465/587 双端口容灾
- **WHEN** `NotificationDispatcher._send_smtp` 向一个或多个收件邮箱（含 `@qq.com`、`@vip.qq.com` 等）发送邮件时，**THE SYSTEM SHALL**：
  1. 自动规范化 QQ/Foxmail 登录账号与发件人地址（纯数字 QQ 号自动补全 `@qq.com`，并在 `smtp.qq.com` 下强制发件邮箱地址与授权登录账号一致以规避 `501/550` 或下游静默丢信）；
  2. 为每位收件人生成符合 RFC 5322 / RFC 2047 标准的 `MIMEMultipart("alternative")` 报文：必须完整包含 `Date`、`Message-ID`、UTF-8 编码 `Subject`、带显示名的 `From`、独立 `To` 头，以及**同时挂载 `text/plain` 纯文本摘要层与 `text/html` 富文本层**；
  3. 逐个收件人校验 `sendmail` 返回的 `refused` 字典与单邮箱异常（防止单地址异常连坐其余收件箱，准确报告成功/失败数），并在 `465` SSL 连接超时/重置时自动降级重试 `587` STARTTLS。

### AC-FD016-002：非零点双档错峰早报看门狗调度、`--skip-if-sent-today` 当日幂等门禁与 `cli notify` 秒级补发工具
- **WHEN** 云端定时早报或管理员通过 CLI 触发研报与通知时，**THE SYSTEM SHALL**：
  1. 将 `.github/workflows/ai_opportunity_radar.yml` 迁出 `00:xx UTC` 全球拥堵时段，配置 **主早报档 `42 22 * * *`（北京时间 `06:42`）+ 兜底看门狗档 `38 23 * * *`（北京时间 `07:38`）** 双档定时，并在 `schedule` 触发时自动启用 `--skip-if-sent-today`，支持 `workflow_dispatch` 下勾选 `resend_only` 3 秒秒级重发最新一期早报；
  2. 在 `backend.cli run --skip-if-sent-today` 中检查最新研报是否已于**当日北京时间（`YYYY-MM-DD`）**生成且至少 1 个外部推送通道 `status == "sent"`：若已送达则 2 秒内幂等跳过（零重复 LLM Token 消耗、零重复邮件打扰），若主档漏跑或上次邮件发送失败则由兜底档自动补跑补发；
  3. 新增 `python3 -m backend.cli notify`（支持 `--latest` 直接重发最新研报邮件并写回投递回执、`--test` 发送连通性诊断邮件、`--strict` 在无通道送达时返回非零退出码），并在 `DualAgentOrchestrator` 中显式打印每条通道投递日志。

### AC-FD016-003：场景 1 巡检实质异动（`--notify-on-delta`）邮件联动与 12 维严苛审计契约升级
- **WHEN** `backend.cli beachhead patrol --notify-on-delta` 或 `feishu_beachhead_patrol.yml` 检测到跨期实质异动（`has_material_delta == True`）时，**THE SYSTEM SHALL**：
  1. 自动通过 `NotificationDispatcher` 向已配置的邮箱/IM 通道投递结构化异动快讯邮件（当 `only_on_change` 且无实质异动时保持静默零刷屏），并在 `.github/workflows/feishu_beachhead_patrol.yml` 中完整注入 `EMAIL_*`、`SMTP_*`、`RESEND_API_KEY` 与 `SERVERCHAN_SENDKEY`；
  2. 升级 `MonetizationReadinessAuditor`（`CHK_CLOUD_WORKFLOWS` 与 `CHK_DIGEST_AND_PRIVACY`）：强制审计 `ai_opportunity_radar.yml` 避开 `00:xx UTC` 拥堵区且具备 `--skip-if-sent-today` 双档看门狗、`feishu_beachhead_patrol.yml` 具备 `SMTP_PASSWORD` + `--notify-on-delta`，以及 RFC 5322 MIME 生成器 100% 含 `Message-ID`、`Date` 与 `text/plain` 双层结构。
