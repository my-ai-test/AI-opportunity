# AI 机会雷达 (AI Opportunity Radar)

一套由**双 Agent 协同驱动**的 AI 新技术分层洞察与自动变现机会评估系统，配套**移动端优先 PWA 应用**（手机浏览器一键添加到主屏幕即可像原生 App 一样离线/在线查看）及**邮件 + 微信生态多通道定期推送**。

---

## 核心双 Agent 架构

### 1. Agent 1：AI 新技术五层 × 三级洞察专家 (`TechInsightAgent`)
并发采集全球一手信号（**HuggingFace Daily Papers**、**ArXiv AI/CL/CV**、**GitHub 飙升开源工程**、**Hacker News 产品发布**），按五层技术栈与三级机会度输出结构化研判，并将**新解锁自动化能力**向下游传递给 Agent 2：
- **L1 算力与底层基建层**：量化推理、KV-Cache 压缩、端侧芯片与批量 API 成本拐点
- **L2 基座模型与架构层**：可验证强化学习推理模型（RLVR）、原生多模态、长上下文与高性价比小模型
- **L3 框架、协议与工具链层**：MCP 协议、Browser/Computer-Use 沙箱、去 AI 味交叉审校管线
- **L4 核心能力原语层**：高角色一致性音视频合成、代码驱动型（HTML-to-Image）杂志级图文排版、仓库级代码自动修复
- **L5 应用场景与产品形态层**：按可验收结果结算（Outcome-as-a-Service）产品与超级个体工作流
- **三级机会等级**：`S级 · 范式拐点（立即可抓）` / `A级 · 红利窗口（1-3月落地）` / `B级 · 趋势储备`

### 2. Agent 2：AI 自动变现与商业套利研究专家 (`MonetizationResearchAgent`)
接收 Agent 1 解锁的技术能力与**实时开源悬赏单（GitHub Open Bounties）**等市场信号，聚焦六大自动/半自动变现赛道输出量化评估卡：
1. **小红书等社媒图文发帖矩阵**（代码驱动杂志级套图 -> 虚拟资料自动发货 / 蒲公英商单 / 买手佣金）
2. **自动承接开发任务并测试交付**（GitHub / Algora 开源悬赏单自动复现修复、外包标准化脚本沙箱 CI 交付）
3. **AI 视频与内容生成变现**（角色一致连载 AI 漫剧/小说推文 CPS、跨境 TikTok Shop 多语种带货混剪）
4. **问题诊断分析处理与验收**（独立站 SEO/性能/安全故障自动巡检体检 PDF + 修复补丁跑分验收）
5. **问答平台答题与分红激励**（知乎好物/盐选、百度知道合伙人/百家号、Quora 高商业意图长尾问题 RAG 深度横评）
6. **微工具与信息差自动化服务**（垂直行业招投标/选品 AI 情报飞书多维表格与年费订阅群机器人）

每个机会均给出：**综合 ROI 评分 (0-100)**、**单管线预估月收益**、**启动成本**、**回本周期**、**毛利率**、**落地难度 (1-10)**、**全链路自动化率 (%)**、**唯一人工卡点**、**SOP 流水线**、**48 小时最小闭环行动清单**与**平台风控红线**。

### 3. Agent 3：机会真机实验与调试沙箱 (`SandboxExperimentRunner`)
拒绝纸上谈兵，为六大变现赛道内置参数化验证探针（支持云端 Actions 自动冒烟 + 界面交互调参压测）：
- 实时生成真实交付物样稿（小红书 3:4 卡片渲染、网站 HTTP/SEO/安全头体检报告、开源悬赏单沙箱复现方案、AI 漫剧分镜与 FFmpeg 合成指令、问答去 AI 味横评表、飞书多维表格推送样刊）。
- 自动执行平台违禁词/风控断言与**单笔经济毛利账本压测**，自动识别并拦截算力成本倒挂与违规风险。

### 4. 四阶机会市场 + 证伪反哺 + `openSDD` 持续演进 (`MarketplaceService`)
- **四阶实证漏斗**：`L0 洞察候选池` → `L1 沙箱调试中` → **`L2 可实现机会库`（硬门禁：必须通过沙箱实测且净毛利 > 0）** → **`L3 高价值重点投入`（自动生成 `openSDD` `L1-FEATURE_SPEC.md` 立项规格书）**。
- **证伪淘汰反哺**：实测不可行的机会归入 `证伪淘汰库`，自动反哺上游 Agent 2 避免重复推荐死路。
- **`openSDD` V5 治理**：通过 `vendor/openSDD` 子模块与 `.github/workflows/sdd_validate.yml` 门禁实现「先写规格与 AC → 任务绑定 → `verify` 测试哈希取证 → CI `validate` 校验」受控持续演进。

---

## 双模式部署指南

### 方式一：全栈实时服务部署（支持手机端随时点按触发、收藏跟进与界面改配置）

#### 本地直接启动
```bash
pip install -r requirements.txt
cp .env.example .env   # 可选：按需配置大模型 Key 或推送密钥；不配也可开箱即用
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

#### Docker 一键常驻启动
```bash
docker compose up -d --build
```
启动后手机或电脑浏览器访问 `http://<服务器IP>:8000`，在手机 Safari / Chrome 点击**「添加到主屏幕」**即可作为独立 App 使用。

---

### 方式二：GitHub Actions + GitHub Pages 零成本 Serverless 模式

无需购买任何服务器：
1. 将代码推送到 GitHub 仓库后，进入仓库 **Settings → Pages**，在 **Build and deployment → Source** 中选择 **GitHub Actions**。
2. 在 **Settings → Secrets and variables → Actions** 中按需添加 Secrets（均可选）：
   - 大模型：`LLM_API_KEY`、`LLM_BASE_URL`（默认 DeepSeek）、`LLM_MODEL`
   - 邮件推送：`EMAIL_ENABLED=true`、`EMAIL_TO`、以及 `RESEND_API_KEY` 或 `SMTP_HOST` / `SMTP_USERNAME` / `SMTP_PASSWORD`
   - 微信与国内 IM 推送：`SERVERCHAN_SENDKEY`（Server酱推个人微信）、`PUSHPLUS_TOKEN`、`FEISHU_WEBHOOK_URL`、`WECOM_WEBHOOK_URL`、`DINGTALK_WEBHOOK_URL`
   - 高 ROI 单独加急提醒阈值：`HIGH_ROI_THRESHOLD`（默认 `82`）
3. 工作流 [`.github/workflows/ai_opportunity_radar.yml`](.github/workflows/ai_opportunity_radar.yml) 每天北京时间 **08:30** 自动运行双 Agent、发送邮件与微信推送，并自动更新 GitHub Pages 手机端 PWA 看板（也可在 Actions 页面随时点击 **Run workflow** 手动触发）。

---

## 命令行单次运行与测试

```bash
# 手动执行一次双 Agent 采集研判并导出静态数据包
python -m backend.cli run --period daily --export-static

# 运行自动化测试套件
pytest -v
```
