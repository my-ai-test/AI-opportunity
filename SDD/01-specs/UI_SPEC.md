---
title: "AI 机会雷达前端 UI 与交互规格"
type: spec
scope: ui
version: "2.0"
status: "approved"
created: "2026-12-15"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# 前端 UI 规格（UI_SPEC v2.0）

## 1. 视觉与排版基调
- **风格**：温暖纸感智库风格（背景 `#F5F3EC`、纯白卡片 `#FFFFFF`、深墨色主文字 `#161615`、森林绿 `#156646` 表示实测可行/正毛利、琥珀橙 `#B45516` 表示高优与人工卡点、深钴蓝 `#1D4D8B` 表示工程探针与技术栈）。
- **技术栈**：语义化 HTML5 + Vanilla CSS Token 设计系统 + 原生 ES Module，双端自适应（移动端底部 5 栏 Tab + 安全区适配；桌面端左侧固定导航 + 右侧滑出实验调试抽屉）。

## 2. 五大主导航结构
1. **总览简报 (`#panel-overview`)**：核心 KPI + 本期联合研判 + 机会市场漏斗转化摘要条 + Top 机会速览。
2. **技术分层 (`#panel-insights`)**：Agent 1 的 L1-L5 五层架构 × S/A/B 三级机会度过滤视图。
3. **机会市场 (`#panel-opportunities`)**：
   - 顶部展示 **四阶漏斗 + 证伪库交互状态栏**（`全部` / `L0 洞察候选` / `L1 沙箱调试` / `L2 可实现库` / `L3 高价值投入` / `证伪淘汰库`）及实时计数。
   - 支持按 **价值分级（S/A/B/C）**、**六大赛道** 筛选及关键词检索。
   - 每张机会卡清晰展示：当前所处阶段徽章、价值等级（S/A/B/C）、理论 ROI vs **沙箱实测可行性分 & 实测净毛利率**，以及一键 **「进入沙箱调试」** 与 **「阶段流转」** 操作。
4. **实验沙箱 (`#panel-sandbox`)**：
   - **交互式机会调试台**：选择任意市场机会 -> 动态加载该赛道专属可调参数表单（如目标网址、悬赏 Issue 链接、小红书细分主题与定价、视频时长与 CPS 佣金等）-> 点击 **「运行真机沙箱实验」**（在静态 GitHub Pages 模式下展示云端 Actions 自动冒烟实测样稿、单笔经济账本与断言详情，同时提供本地/浏览器实时参数沙箱重算与 Actions 触发指引；在全栈服务模式下直连后端实时执行真机探针）。
   - **四维实验证据面板**：① 逐项通过/失败断言表；② 单笔实测经济账本（收入/API成本/净毛利/耗时）；③ 真实产出样稿可视化预览（如渲染出的小红书卡片样稿、网站体检报告、悬赏单可测性扫描单）；④ 探针执行日志与调优建议。
5. **推送/设置 (`#panel-settings`)**：PWA 安装引导、定时 Cron、DeepSeek/LLM 接口、邮件与微信生态推送及 `openSDD` 架构治理状态说明。

## 3. 响应式断点与移动端竖屏防重叠规范（FD-002）
- **移动端竖屏（`< 640px`）**：
  - 顶部栏 `.top-header` 必须采用**上下双行纵向堆叠**（`flex-direction: column; align-items: stretch`）：第一行完整展示应用图标、主标题 `<h1>` 与副标题（`.brand-group` 与 `.brand-titles` 均强制设置 `min-width: 0` 防止长文本撑破容器）；第二行 `.header-actions` 采用双列等宽网格（`grid-template-columns: repeat(2, minmax(0, 1fr))`）放置「邮件预览」与「立即运行洞察/云端运行」按钮，彻底消除竖屏标题与按钮重叠。
  - 报告期数下拉容器 `.report-switcher-select` 在竖屏下占满 `100%` 宽度；沙箱单笔经济账本 `.ledger-metrics-grid` 在竖屏下采用 `2×2` 网格防数字挤压。
- **横屏手机 / 平板 / 桌面端（`>= 640px`）**：
  - `.top-header` 切换为左右单行分布（`flex-direction: row; justify-content: space-between`），依靠 `.brand-group` 与 `.brand-titles` 的 `min-width: 0` 与 `flex: 1` 保持与右侧按钮区的安全间距。

## 4. 跨期同源归并标识与沙箱细分预填展示规范（FD-003）
- 当机会条目跨多期研报被印证或归并（`report_occurrences > 1`）时，机会卡片顶部徽章组展示 `跨期印证 N 次` 标签；若 `merged_titles` 非空，在机会详情抽屉中展示「已归并同源方案」折叠/摘要列表，向用户透明呈现跨期合并轨迹。
- 在实验沙箱（`#panel-sandbox`）加载尚未运行实验的候选机会参数时，优先读取该机会携带的 `sandbox_params_hint` 覆盖赛道通用默认值。

## 5. 推送设置页分层配置引导规范（FD-004）
- 在「推送/设置 (`#panel-settings`)」中明确提供 GitHub Actions `Secrets`（只放密码/API Key/SendKey）与 `Variables`（放 `EMAIL_ENABLED`、`EMAIL_TO` 等可随时查看与换行原位追加的配置）分层对照卡片，收件人输入框兼容换行及中英文逗号/分号分隔。

