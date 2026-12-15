# FD-002 测试设计计划：移动端竖屏顶部操作栏与邮件报告响应式防重叠优化

关联规格：`SDD/01-specs/features/FD-002-mobile-responsive-layout/spec.md`
关联 UI 规格：`SDD/01-specs/UI_SPEC.md` §3
测试文件：`tests/test_mobile_responsive_layout.py`

---

## AC 场景映射表

| AC 编号 | 测试用例函数标识 | 场景类型 | 输入与检查目标 | 期望断言 |
|---------|------------------|----------|----------------|----------|
| `AC-FD002-001` | `test_ac_fd002_001_mobile_header_stack_and_min_width_guards` | CSS/DOM 布局规则校验 | 解析 `frontend/css/index.css` 与 `frontend/index.html` 的 `.top-header`、`.brand-group`、`.brand-titles`、`.header-actions` 及 `@media (min-width: 640px)` 规则 | 默认移动竖屏 `.top-header` 为 `flex-direction: column`；`.brand-titles` 包含 `min-width: 0`；`.header-actions` 为双列网格；`>= 640px` 媒体查询切换为 `flex-direction: row` |
| `AC-FD002-002` | `test_ac_fd002_002_static_email_preview_and_narrow_grids` | 前端交互与窄屏网格校验 | 检查 `frontend/index.html`、`.report-switcher-select`、`.ledger-metrics-grid` 及 `frontend/js/app.js` 中 `openEmailPreviewDrawer` 静态模式渲染逻辑 | 静态模式 `openEmailPreviewDrawer` 构建真实报告邮件 HTML `srcdoc` 预览而非纯文字提示；`.ledger-metrics-grid` 默认 2 列、`>= 640px` 升为 4 列 |
| `AC-FD002-003` | `test_ac_fd002_003_email_html_mobile_wrap_and_two_col_table` | 邮件渲染校验 | 调用 `render_report_email_html` 生成 HTML 邮件文本 | 机会卡片徽章行包含 `flex-wrap:wrap` 与 `gap:`，且指标表不再将 4 个单元格硬挤在同一窄行，确保 QQ 邮箱手机端无重叠 |
