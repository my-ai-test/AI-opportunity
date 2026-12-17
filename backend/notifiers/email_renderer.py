from __future__ import annotations

import html
from backend.models import (
    IntelligenceReport,
    MonetizationOpportunity,
    SourceSignal,
    SurvivalLedgerSummary,
)


def _esc(text: str) -> str:
    return html.escape(str(text or ""))


def _resolve_leads(
    report: IntelligenceReport, payable_leads: list[SourceSignal] | None
) -> list[SourceSignal]:
    if payable_leads is not None:
        return list(payable_leads)[:5]
    return [s for s in (report.raw_signals or []) if s.signal_intent == "payable_lead"][:5]


def render_report_email_html(
    report: IntelligenceReport,
    app_url: str = "http://localhost:8000",
    ledger_summary: SurvivalLedgerSummary | None = None,
    payable_leads: list[SourceSignal] | None = None,
) -> str:
    """Renders a mobile-friendly editorial HTML email with survival cashflow scoreboard & payable buyer leads."""
    takeaways_html = "".join(
        f'<li style="margin-bottom:8px;color:#2c2b28;line-height:1.6;">{_esc(item)}</li>'
        for item in report.key_takeaways
    )

    survival_html = ""
    if ledger_summary is not None:
        gap_yuan = round(max(0.0, ledger_summary.monthly_target_yuan - ledger_summary.month_net_profit_yuan), 2)
        survival_html = f"""
      <div style="background:#161615;color:#F7F6F2;padding:16px;border-radius:10px;margin-bottom:18px;">
        <div style="font-size:11px;font-weight:700;letter-spacing:1px;color:#B8B4AA;margin-bottom:6px;">
          SUPER-INDIVIDUAL SURVIVAL SCOREBOARD · 月度实盘生存现金流记分牌
        </div>
        <div style="font-size:16px;font-weight:700;margin-bottom:10px;line-height:1.4;">
          本月实盘净利 <span style="color:#4ADE80;">¥{ledger_summary.month_net_profit_yuan:,.2f}</span>
          / 目标 ¥{ledger_summary.monthly_target_yuan:,.0f}（达成率 {ledger_summary.target_progress_pct:.1f}%）
        </div>
        <table style="width:100%;border-collapse:collapse;font-size:12.5px;background:#222220;border-radius:8px;table-layout:fixed;">
          <tr>
            <td style="width:50%;padding:8px 10px;border-bottom:1px solid #33322E;border-right:1px solid #33322E;word-break:break-word;">
              <div style="color:#B8B4AA;font-size:11px;">距离月度生存线差额</div>
              <div style="font-weight:700;color:#FFFFFF;">¥{gap_yuan:,.2f}</div>
            </td>
            <td style="width:50%;padding:8px 10px;border-bottom:1px solid #33322E;word-break:break-word;">
              <div style="color:#B8B4AA;font-size:11px;">本月实收 / 算力成本</div>
              <div style="font-weight:700;color:#FFFFFF;">¥{ledger_summary.month_revenue_yuan:,.2f} / ¥{ledger_summary.month_cost_yuan:,.2f}</div>
            </td>
          </tr>
          <tr>
            <td style="width:50%;padding:8px 10px;border-right:1px solid #33322E;word-break:break-word;">
              <div style="color:#B8B4AA;font-size:11px;">实盘盈利赢家（优先扩品）</div>
              <div style="font-weight:700;color:#4ADE80;">{ledger_summary.proven_winner_count} 个专案</div>
            </td>
            <td style="width:50%;padding:8px 10px;word-break:break-word;">
              <div style="color:#B8B4AA;font-size:11px;">止损熔断预警（果断避坑）</div>
              <div style="font-weight:700;color:#FBBF24;">{ledger_summary.stop_loss_warning_count} 个专案</div>
            </td>
          </tr>
        </table>
      </div>"""

    leads = _resolve_leads(report, payable_leads)
    leads_section_html = ""
    if leads:
        lead_items_html = ""
        for ld in leads:
            payout_tag = ld.estimated_payout or "实单需求"
            lead_items_html += f"""
            <div style="padding:11px 12px;border-bottom:1px solid #ECE9E1;">
              <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-bottom:4px;">
                <span style="font-size:11.5px;font-weight:700;background:#EAF5F0;color:#156646;padding:2px 7px;border-radius:4px;">
                  {_esc(ld.source_label)}
                </span>
                <span style="font-size:11.5px;font-weight:700;background:#FDF1E7;color:#B45516;padding:2px 7px;border-radius:4px;">
                  {_esc(payout_tag)}
                </span>
              </div>
              <a href="{_esc(ld.url)}" style="font-size:14px;font-weight:700;color:#1D4D8B;text-decoration:none;line-height:1.45;display:block;">
                ↗ {_esc(ld.title)}
              </a>
            </div>"""
        leads_section_html = f"""
      <h2 style="font-size:18px;color:#141413;margin:0 0 10px 0;">今日高确定性买单实单线索速递（开信即抢单）</h2>
      <div style="background:#FFFFFF;border:1px solid #E6E3DC;border-radius:10px;margin-bottom:22px;overflow:hidden;">
        {lead_items_html}
      </div>"""

    insights_html = ""
    for ins in report.tech_insights:
        grade_bg = "#176B4A" if ins.grade.value == "S" else ("#1E4E8C" if ins.grade.value == "A" else "#6B6860")
        insights_html += f"""
        <div style="padding:16px;border:1px solid #E6E3DC;border-radius:10px;margin-bottom:12px;background:#FFFFFF;">
          <div style="margin-bottom:8px;">
            <span style="display:inline-block;padding:2px 8px;border-radius:4px;background:#F0EEE9;color:#141413;font-size:12px;font-weight:700;margin-right:6px;">
              {_esc(ins.layer_code)} · {_esc(ins.layer_name)}
            </span>
            <span style="display:inline-block;padding:2px 8px;border-radius:4px;background:{grade_bg};color:#FFFFFF;font-size:12px;font-weight:600;">
              {_esc(ins.grade_label)}
            </span>
          </div>
          <div style="font-size:16px;font-weight:700;color:#141413;margin-bottom:6px;line-height:1.4;">{_esc(ins.title)}</div>
          <div style="font-size:14px;color:#4A4843;line-height:1.6;margin-bottom:8px;">{_esc(ins.summary)}</div>
          <div style="font-size:13px;color:#176B4A;background:#EFF7F3;padding:8px 10px;border-radius:6px;">
            <strong>商业拐点：</strong>{_esc(ins.breakthrough_point)}（成熟度 {ins.maturity_score}/100 · {_esc(ins.cost_trend)}）
          </div>
        </div>
        """

    opps_html = ""
    for opp in report.opportunities:
        badge_color = "#B85A19" if opp.roi_score >= 85 else "#176B4A"
        platforms = " / ".join(opp.target_platforms[:3])
        mvp_steps = "".join(
            f'<li style="margin-bottom:4px;">{_esc(step)}</li>' for step in opp.mvp_48h_plan[:3]
        )
        opps_html += f"""
        <div style="padding:16px;border:1px solid #E6E3DC;border-radius:10px;margin-bottom:14px;background:#FFFFFF;">
          <div style="display:flex;flex-wrap:wrap;gap:6px;justify-content:space-between;align-items:center;margin-bottom:8px;">
            <span style="font-size:12px;font-weight:700;color:#57554F;background:#F3F1EC;padding:3px 8px;border-radius:4px;">
              {_esc(opp.track_name)}
            </span>
            <span style="font-size:12.5px;font-weight:700;color:#FFFFFF;background:{badge_color};padding:3px 10px;border-radius:99px;">
              综合 ROI {opp.roi_score} · 自动化 {opp.automation_rate}%
            </span>
          </div>
          <div style="font-size:17px;font-weight:700;color:#141413;margin-bottom:6px;line-height:1.4;">{_esc(opp.title)}</div>
          <div style="font-size:14px;color:#4A4843;margin-bottom:12px;line-height:1.55;">{_esc(opp.tagline)}</div>
          <table style="width:100%;border-collapse:collapse;font-size:13px;margin-bottom:12px;background:#FAF9F6;border-radius:8px;table-layout:fixed;">
            <tr>
              <td style="width:50%;padding:8px 10px;border-bottom:1px solid #ECE9E1;border-right:1px solid #ECE9E1;vertical-align:top;word-break:break-word;">
                <div style="font-size:11.5px;color:#6E6B64;margin-bottom:2px;">预估月收益</div>
                <div style="font-weight:700;color:#176B4A;">{_esc(opp.expected_monthly_revenue)}</div>
              </td>
              <td style="width:50%;padding:8px 10px;border-bottom:1px solid #ECE9E1;vertical-align:top;word-break:break-word;">
                <div style="font-size:11.5px;color:#6E6B64;margin-bottom:2px;">启动成本</div>
                <div style="font-weight:600;color:#141413;">{_esc(opp.startup_cost)}</div>
              </td>
            </tr>
            <tr>
              <td style="width:50%;padding:8px 10px;border-right:1px solid #ECE9E1;vertical-align:top;word-break:break-word;">
                <div style="font-size:11.5px;color:#6E6B64;margin-bottom:2px;">回本周期</div>
                <div style="font-weight:600;color:#141413;">{_esc(opp.payback_period)}</div>
              </td>
              <td style="width:50%;padding:8px 10px;vertical-align:top;word-break:break-word;">
                <div style="font-size:11.5px;color:#6E6B64;margin-bottom:2px;">落地难度</div>
                <div style="font-weight:600;color:#141413;">{opp.difficulty_score}/10 ({_esc(opp.difficulty_level)})</div>
              </td>
            </tr>
          </table>
          <div style="font-size:13px;color:#2C2B28;margin-bottom:6px;"><strong>适用平台：</strong>{_esc(platforms)}</div>
          <div style="font-size:13px;color:#2C2B28;margin-bottom:8px;"><strong>人工卡点：</strong>{_esc(opp.human_checkpoint)}</div>
          <div style="font-size:13px;color:#3D3B37;background:#F7F6F2;padding:10px 12px;border-radius:6px;">
            <strong>48小时最小闭环验证：</strong>
            <ol style="margin:6px 0 0 18px;padding:0;line-height:1.55;">{mvp_steps}</ol>
          </div>
        </div>
        """

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1.0"></head>
<body style="margin:0;padding:0;background-color:#F4F2ED;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;">
  <div style="max-width:680px;margin:0 auto;padding:24px 14px;">
    <div style="background:#141413;color:#F7F6F2;padding:24px;border-radius:14px 14px 0 0;">
      <div style="font-size:12px;letter-spacing:1.2px;text-transform:uppercase;color:#B8B4AA;margin-bottom:6px;">
        AI OPPORTUNITY RADAR · 超级个体实盘变现与洞察早报
      </div>
      <h1 style="margin:0 0 10px 0;font-size:22px;line-height:1.35;color:#FFFFFF;">{_esc(report.title)}</h1>
      <div style="font-size:13px;color:#D0CCC2;">
        生成时间：{_esc(report.generated_at)} · 引擎：{_esc(report.engine_mode)} · 高ROI机会：{report.high_roi_count} 个
      </div>
    </div>

    <div style="background:#FAF9F5;padding:22px;border:1px solid #E6E3DC;border-top:none;border-radius:0 0 14px 14px;">
      {survival_html}
      <div style="background:#FFFFFF;padding:16px;border-radius:10px;border:1px solid #E6E3DC;margin-bottom:22px;">
        <div style="font-size:14px;font-weight:700;color:#141413;margin-bottom:8px;">本期全景摘要</div>
        <p style="margin:0 0 12px 0;font-size:14px;color:#3D3B37;line-height:1.65;">{_esc(report.executive_summary)}</p>
        <ul style="margin:0;padding-left:18px;font-size:14px;">{takeaways_html}</ul>
      </div>

      {leads_section_html}

      <h2 style="font-size:18px;color:#141413;margin:0 0 12px 0;">一、Agent 1：AI 新技术五层架构洞察（L1 - L5）</h2>
      {insights_html}

      <h2 style="font-size:18px;color:#141413;margin:24px 0 12px 0;">二、Agent 2：AI 自动变现机会与 ROI 评估榜</h2>
      {opps_html}

      <div style="text-align:center;margin-top:26px;padding-top:18px;border-top:1px solid #E6E3DC;">
        <a href="{_esc(_owner_dashboard_url(app_url))}" style="display:inline-block;background:#141413;color:#FFFFFF;text-decoration:none;padding:12px 26px;border-radius:8px;font-size:14px;font-weight:600;">
          打开交互看板下载 .zip 投产包 & 实盘记账
        </a>
      </div>
    </div>
  </div>
</body>
</html>"""


def _owner_dashboard_url(app_url: str) -> str:
    clean = (app_url or "").strip()
    if not clean or "owner=" in clean:
        return clean
    sep = "&" if "?" in clean else "?"
    return f"{clean}{sep}owner=hawkeye"


def render_high_roi_alert_html(
    opportunities: list[MonetizationOpportunity], threshold: int, app_url: str = "http://localhost:8000"
) -> str:
    """Renders a focused urgent alert HTML email when new High-ROI opportunities appear."""
    cards = ""
    for opp in opportunities:
        cards += f"""
        <div style="padding:16px;border:1px solid #E7D5C7;border-radius:10px;background:#FFFFFF;margin-bottom:12px;">
          <div style="font-size:13px;font-weight:700;color:#B85A19;margin-bottom:4px;">
            ⚡ ROI {opp.roi_score}/100 · 自动化率 {opp.automation_rate}% · 难度 {opp.difficulty_score}/10
          </div>
          <div style="font-size:17px;font-weight:700;color:#141413;margin-bottom:6px;">{_esc(opp.title)}</div>
          <div style="font-size:14px;color:#4A4843;margin-bottom:10px;line-height:1.55;">{_esc(opp.tagline)}</div>
          <div style="font-size:13px;color:#176B4A;font-weight:600;margin-bottom:6px;">
            预估月收益：{_esc(opp.expected_monthly_revenue)} ｜ 启动成本：{_esc(opp.startup_cost)} ｜ 回本：{_esc(opp.payback_period)}
          </div>
          <div style="font-size:13px;color:#3D3B37;">首步验证：{_esc(opp.mvp_48h_plan[0] if opp.mvp_48h_plan else opp.human_checkpoint)}</div>
        </div>
        """

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<body style="margin:0;padding:20px 12px;background:#F4F2ED;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif;">
  <div style="max-width:620px;margin:0 auto;background:#FFFDF9;border:1px solid #E5D4C6;border-radius:14px;overflow:hidden;">
    <div style="background:#B85A19;color:#FFFFFF;padding:18px 22px;">
      <div style="font-size:12px;font-weight:700;letter-spacing:1px;">HIGH-ROI OPPORTUNITY ALERT</div>
      <h1 style="margin:4px 0 0 0;font-size:20px;">发现 {len(opportunities)} 个新晋高 ROI 自动变现机会（≥ {threshold} 分）</h1>
    </div>
    <div style="padding:20px;">
      {cards}
      <div style="text-align:center;margin-top:18px;">
        <a href="{_esc(_owner_dashboard_url(app_url))}" style="display:inline-block;background:#141413;color:#FFFFFF;text-decoration:none;padding:11px 22px;border-radius:8px;font-size:14px;font-weight:600;">
          立即在手机端查看完整流水线与风控要点
        </a>
      </div>
    </div>
  </div>
</body>
</html>"""


def render_markdown_digest(
    report: IntelligenceReport,
    app_url: str = "http://localhost:8000",
    ledger_summary: SurvivalLedgerSummary | None = None,
    payable_leads: list[SourceSignal] | None = None,
) -> str:
    """Renders compact Markdown for WeCom, Feishu, DingTalk, ServerChan, and PushPlus."""
    lines = [
        f"## {report.title}",
        f"> 生成时间：{report.generated_at} ｜ 高ROI机会：**{report.high_roi_count}** 个",
        "",
    ]

    if ledger_summary is not None:
        gap_yuan = round(max(0.0, ledger_summary.monthly_target_yuan - ledger_summary.month_net_profit_yuan), 2)
        lines.extend(
            [
                "### 💰 月度实盘生存现金流记分牌",
                f"- **本月实盘净利**：`¥{ledger_summary.month_net_profit_yuan:,.2f}` / 目标 `¥{ledger_summary.monthly_target_yuan:,.0f}`（达成率 `{ledger_summary.target_progress_pct:.1f}%` · 差额 `¥{gap_yuan:,.2f}`）",
                f"- **飞轮状态**：实盘盈利赢家 `{ledger_summary.proven_winner_count}` 个 ｜ 止损熔断预警 `{ledger_summary.stop_loss_warning_count}` 个",
                "",
            ]
        )

    lines.append(f"**核心研判**：{report.executive_summary}")
    lines.append("")

    leads = _resolve_leads(report, payable_leads)
    if leads:
        lines.append("### 🎯 今日高确定性买单实单线索速递")
        for ld in leads:
            payout_tag = ld.estimated_payout or "实单需求"
            lines.append(f"- **[{payout_tag}]** [{ld.title}]({ld.url})（{ld.source_label}）")
        lines.append("")

    lines.append("### 一、Agent 1 新技术分层重点（S/A级）")
    for ins in report.tech_insights[:5]:
        lines.append(f"- **[{ins.layer_code}·{ins.grade.value}级] {ins.title}**：{ins.breakthrough_point}")

    lines.append("")
    lines.append("### 二、Agent 2 自动变现机会 TOP 榜")
    for idx, opp in enumerate(report.opportunities[:5], start=1):
        lines.append(
            f"{idx}. **{opp.title}**（ROI `{opp.roi_score}` | 自动化 `{opp.automation_rate}%` | 难度 `{opp.difficulty_score}/10`）\n"
            f"   - 预估月收益：{opp.expected_monthly_revenue} ｜ 回本：{opp.payback_period}"
        )

    lines.append("")
    lines.append(f"[点击在手机端打开交互看板下载投产包 & 记账]({_owner_dashboard_url(app_url)})")
    return "\n".join(lines)


def render_high_roi_markdown(
    opportunities: list[MonetizationOpportunity], threshold: int, app_url: str = "http://localhost:8000"
) -> str:
    lines = [
        f"## ⚡ 高 ROI 自动变现机会即时提醒（阈值 ≥ {threshold}）",
        f"刚刚检测到 **{len(opportunities)}** 个高评分新变现闭环：",
        "",
    ]
    for idx, opp in enumerate(opportunities, start=1):
        first_step = opp.mvp_48h_plan[0] if opp.mvp_48h_plan else opp.human_checkpoint
        lines.append(
            f"### {idx}. {opp.title}\n"
            f"- **综合评分**：ROI `{opp.roi_score}/100` ｜ 自动化率 `{opp.automation_rate}%` ｜ 难度 `{opp.difficulty_score}/10`\n"
            f"- **收益与成本**：月收益 {opp.expected_monthly_revenue} ｜ 成本 {opp.startup_cost} ｜ 回本 {opp.payback_period}\n"
            f"- **适用平台**：{' / '.join(opp.target_platforms[:3])}\n"
            f"- **48h 首步行动**：{first_step}\n"
        )
    lines.append(f"[在手机端查看完整 SOP 与风控细则]({_owner_dashboard_url(app_url)})")
    return "\n".join(lines)
