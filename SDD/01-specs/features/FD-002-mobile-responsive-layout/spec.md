---
title: "移动端竖屏顶部操作栏与邮件报告响应式防重叠优化"
type: feature-spec
id: "002"
status: "approved"
priority: "P0"
created: "2026-12-15"
author: "AI Opportunity Team"
depends_on: ["001"]
required_by: []
layer: "C"
mvp: true
release: "v2.0.1"
product_spec_ref: "SDD/01-specs/PRODUCT_SPEC.md v2.0"
constitution_ref: "SDD/00-constitution/CONSTITUTION.md v1.0"
---

# FD-002: 移动端竖屏顶部操作栏与邮件报告响应式防重叠优化

## 概述

修复移动端竖屏（如手机浏览器或 QQ 邮箱内置网页视图，宽度 `320px ~ 430px`）下顶部标题「AI 机会雷达」与右侧「邮件预览」「立即运行洞察」按钮发生水平溢出覆盖的问题，并同步优化静态托管模式下的「邮件预览」真实排版展示与 HTML 邮件窄屏卡片适应性。

**范围边界（Out of Scope）**:
- 不改变后端业务数据模型与 API 路由结构。

---

## 用户故事

### US-001: 手机竖屏与横屏无重叠清晰阅读
作为 **使用手机竖屏或从 QQ 邮箱点开网页报告的用户**，
我想要 **顶部标题「AI 机会雷达」与「邮件预览 / 立即运行洞察」操作按钮在竖屏下上下清晰分区排列、在横屏与电脑端左右合理隔离**，
以便 **在任何屏幕宽度与旋转方向下都不会出现文字与按钮互相覆盖，且单手易于点击**。

---

## 验收标准

### AC-FD002-001: 移动端竖屏双行堆叠与横屏单行防溢出布局 [类型: UI响应式] [状态: DONE]
WHEN 页面在窄屏竖屏视口（宽度 `< 640px`）下渲染 `.top-header`
THE SYSTEM SHALL 将 `.brand-group`（含设置 `min-width: 0` 的 `.brand-titles`）与 `.header-actions` 纵向分行排列，`.header-actions` 内两个按钮等宽并排且与标题区块零几何重叠；当视口宽度 `>= 640px`（横屏/平板/桌面）时切换为左右单行隔离排列。

### AC-FD002-002: 静态看板邮件真实排版预览与窄屏网格自适应 [类型: 交互与布局] [状态: DONE]
WHEN 用户在 GitHub Pages 静态模式或服务端模式下点击 `#btn-email-preview`，或在窄屏下查看期数选择器与沙箱经济账本
THE SYSTEM SHALL 在抽屉内渲染当前研报的完整结构化邮件预览视图（静态模式使用客户端 HTML 邮件预览，服务端模式使用预览端点），且期数下拉框与沙箱 `2×2` 账本网格在竖屏下无水平溢出。

### AC-FD002-003: HTML 邮件卡片头部与指标表窄屏防挤压 [类型: 邮件排版] [状态: DONE]
WHEN `email_renderer.py` 生成定期 HTML 研报邮件并在手机邮箱客户端窄屏查看
THE SYSTEM SHALL 为机会卡片顶部赛道/ROI 徽章栏启用 `flex-wrap: wrap` 与间距保护，并将财务指标表调整为窄屏友好的双列自适应结构，防止文字挤压重叠。
