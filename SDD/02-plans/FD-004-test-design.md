# FD-004 测试场景设计计划（Test Design Plan）

- **关联规格**：`SDD/01-specs/features/FD-004-tiered-config-and-recipient-privacy/spec.md`
- **测试文件**：`tests/test_tiered_config_and_privacy.py`
- **执行命令**：`python3 -B -m pytest -v`

## 1. 六层模型场景推导

| 场景编号 | 绑定 AC | 覆盖层次 | 前置条件 / 输入 | 预期业务结果（断言依据） |
|---|---|---|---|---|
| T-FD004-01 | `AC-FD004-001` | L1 等价类 + L2 空串边界 | 环境变量 `EMAIL_ENABLED=""`、`HIGH_ROI_THRESHOLD=""`、`LLM_MODEL=""`（模拟 Actions 未命中 `vars`/`secrets` 展开为空串）vs 显式注入 `EMAIL_ENABLED="true"`、`HIGH_ROI_THRESHOLD="88"` | 空串安全回退至 `config/radar_defaults.json` 基线值而不报错；显式非空值准确覆盖默认配置 |
| T-FD004-02 | `AC-FD004-002` | L1/L2/L5 多分隔符组合 + L6 非法片段 | `EMAIL_TO` 混合多行换行、中文逗号 `，`、中文分号 `；`、英文逗号及大小写重复项，叠加 `EMAIL_TO_EXTRA` 新增邮箱与空白/无 `@` 脏数据 | 返回保序去重后的合法邮箱列表（包含主列表与增量追加邮箱，剔除脏片段与重复项） |
| T-FD004-03 | `AC-FD004-003` | L1 等价类 + L6 隐私防泄漏 | Mock SMTP 发送多收件人邮件，校验返回的 `notification_results` `detail`；同时扫描 `frontend/data/latest.json` 及 `frontend/data/reports/*.json` | SMTP 实际投递收到完整未脱敏收件人数组，但持久化 `detail` 仅输出 `ya***01@qq.com` 等掩码格式及收件人数；线上全部静态 JSON 文件不含明文私人收件邮箱 |
| T-FD004-04 | `AC-FD004-004` | L1 契约校验 | 检查 `.github/workflows/ai_opportunity_radar.yml`、`config/radar_defaults.json` 与 `frontend/index.html` | 工作流包含 `vars.EMAIL_ENABLED`、`vars.EMAIL_TO`、`vars.LLM_MODEL` 优先读取与 `extra_email_to` 手动追加输入；前端设置面板包含 `Repository variables` 与多行/多分隔符收件人说明 |
