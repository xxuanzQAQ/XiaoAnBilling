"""三张卡片的 HTML 复刻：状态、查询、列表。"""

from __future__ import annotations

from html import escape
from typing import Sequence
from datetime import date, datetime
from dataclasses import dataclass

from .css import get_common_css
from ..xiaoan_group import (
    PaidRecord,
    js_round,
    now_string,
    format_owner_qq,
    get_diff_days,
    has_ai_service,
)


@dataclass(frozen=True, slots=True)
class ServerInfo:
    bot_name: str = "--"
    bot_qq: str = "--"
    bot_runtime: str = "--"
    sys_uptime: str = "--"
    cpu_text: str = "--"
    cpu_pct: int = 0
    mem_text: str = "--"
    mem_pct: int = 0


def _parse_add_time(value: str) -> datetime | None:
    try:
        return datetime.strptime(value.strip()[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def _parse_expire(value: str) -> date | None:
    try:
        return datetime.strptime(value.strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _service_progress(add_time: str, expire_time: str, days: int) -> tuple[int, int, int]:
    add_dt = _parse_add_time(add_time)
    expire_date = _parse_expire(expire_time)
    if add_dt is not None and expire_date is not None:
        total = max(1, (datetime.combine(expire_date, datetime.min.time()) - add_dt).days)
    else:
        total = 30
    used = max(0, total - max(0, days))
    pct = min(100, js_round((used / total) * 100)) if total else 0
    return total, used, pct


def build_status_html(
    group: PaidRecord,
    days: int,
    group_name: str,
    group_id: str,
    group_avatar_url: str,
    server_info: ServerInfo,
    now: str | None = None,
) -> str:
    status_text = "已过期" if days < 0 else ("续费预警" if days <= 3 else "运行正常")
    status_color = "#FF3B30" if days < 0 else ("#FF9500" if days <= 3 else "#1a7a4a")
    if days < 0:
        dot_style = "background:#FF3B30;box-shadow:0 0 8px rgba(255,59,48,0.6);"
    elif days <= 3:
        dot_style = "background:#FF9500;box-shadow:0 0 8px rgba(255,149,0,0.6);"
    else:
        dot_style = ""

    total, used, pct = _service_progress(group.add_time, group.expire_time, days)
    bar_color = "red" if days < 0 else ("orange" if days <= 3 else "blue")
    cpu_color = "red" if server_info.cpu_pct >= 85 else ("orange" if server_info.cpu_pct >= 60 else "teal")
    mem_color = "red" if server_info.mem_pct >= 85 else ("orange" if server_info.mem_pct >= 60 else "green")
    add_time_text = group.add_time[:10] if group.add_time else "未知"
    expire_state = f"逾期 {abs(days)} 天" if days < 0 else f"剩余 {days} 天"
    days_value = abs(days) if days < 0 else days
    days_label = "逾期天数" if days < 0 else "剩余天数"
    owner_qq = format_owner_qq(group.owner_qq) or "未配置"
    tier = group.tier
    expire_time = group.expire_time
    current = now or now_string()
    cjk_source = "已开启" if has_ai_service(group.tier) else "普通版不包含"
    safe_group_name = escape(group_name)
    safe_group_id = escape(group_id)
    safe_avatar = escape(group_avatar_url, quote=True)

    return f"""<!DOCTYPE html><html lang="zh"><head><meta charset="UTF-8"/>
    <meta name="viewport" content="width=device-width,initial-scale=1"/>
    <title>小岸状态</title>
    <style>{get_common_css()}</style></head><body>
    <div class="container">
      <div class="cute-card">

        <div class="header">
          <div class="title">小岸运行状态</div>
          <div class="status-badge" style="color:{status_color};">
            <div class="status-dot" style="{dot_style}"></div>{status_text}
          </div>
        </div>

        <div class="group-banner">
          <img class="group-avatar" src="{safe_avatar}" onerror="this.src='https://p.qlogo.cn/gh/{safe_group_id}/{safe_group_id}/100'" />
          <div class="group-meta">
            <div class="group-name">{safe_group_name}</div>
            <div class="group-id"># {safe_group_id}</div>
          </div>
        </div>

        <div class="stats-grid">
          <div class="stat-item">
            <div class="stat-val">{days_value}</div>
            <div class="stat-lbl">{days_label}</div>
          </div>
          <div class="stat-item">
            <div class="stat-val" style="font-size:20px;padding-top:4px;">{escape(tier)}</div>
            <div class="stat-lbl">服务档位</div>
          </div>
          <div class="stat-item">
            <div class="stat-val" style="font-size:16px;padding-top:8px;">{escape(owner_qq)}</div>
            <div class="stat-lbl">领养人</div>
          </div>
        </div>

        <div class="pb-wrap">
          <div class="section-title">SERVICE</div>
          <div class="pb-block">
            <div class="pb-header">
              <span class="pb-label">服务有效期</span>
              <span class="pb-value">{escape(expire_time)}&nbsp;&nbsp;{expire_state}</span>
            </div>
            <div class="pb-track">
              <div class="pb-fill {bar_color}" style="width:{pct}%;"></div>
            </div>
            <div class="pb-sub">入库 {add_time_text} &nbsp;·&nbsp; 已用 {used} 天 / 共 {total} 天&nbsp;({pct}%)</div>
          </div>
        </div>

        <div class="pb-wrap">
          <div class="section-title">SERVER</div>
          <div class="info-row">
            <span class="info-lbl">Bot 昵称</span>
            <span class="info-val">{escape(server_info.bot_name or "--")}</span>
          </div>
          <div class="info-row">
            <span class="info-lbl">Bot QQ</span>
            <span class="info-val">{escape(server_info.bot_qq or "--")}</span>
          </div>
          <div class="info-row">
            <span class="info-lbl">Bot 运行时长</span>
            <span class="info-val">{escape(server_info.bot_runtime or "--")}</span>
          </div>
          <div class="info-row">
            <span class="info-lbl">AI 服务</span>
            <span class="info-val">{cjk_source}</span>
          </div>
          <div class="info-row">
            <span class="info-lbl">系统运行时长</span>
            <span class="info-val">{escape(server_info.sys_uptime or "--")}</span>
          </div>
          <div class="pb-block">
            <div class="pb-header">
              <span class="pb-label">CPU</span>
              <span class="pb-value">{escape(server_info.cpu_text or "--")}</span>
            </div>
            <div class="pb-track">
              <div class="pb-fill {cpu_color}" style="width:{server_info.cpu_pct}%;"></div>
            </div>
          </div>
          <div class="pb-block">
            <div class="pb-header">
              <span class="pb-label">RAM</span>
              <span class="pb-value">{escape(server_info.mem_text or "--")}</span>
            </div>
            <div class="pb-track">
              <div class="pb-fill {mem_color}" style="width:{server_info.mem_pct}%;"></div>
            </div>
          </div>
        </div>

      </div>
      <div style="text-align:center;color:var(--text-light);font-size:12px;font-weight:600;">作者vx: Spread00 · 售后群: 1040687058&nbsp;&nbsp;{current}</div>
    </div>
    </body></html>"""


def build_search_html(group: PaidRecord, days: int, now: str | None = None) -> str:
    status_class = "expired" if days < 0 else ("warning" if days <= 3 else "active")
    status_text = "已过期" if days < 0 else ("临期预警" if days <= 3 else "授权有效")
    current = now or now_string()
    dot_class = "" if status_class == "active" else f"bg-{status_class}"
    dot_style = (
        "" if status_class == "active" else "background: var(--ios-indigo); box-shadow: 0 0 10px var(--ios-indigo);"
    )
    days_value = abs(days) if days < 0 else days
    days_label = "逾期天数" if days < 0 else "剩余天数"
    group_id = escape(group.group)
    tier = escape(group.tier)
    owner_qq = escape(format_owner_qq(group.owner_qq) or "暂无")
    expire_time = escape(group.expire_time)
    add_time = escape(group.add_time or "系统补录")
    ai_text = "已开启" if has_ai_service(group.tier) else "普通版不包含"

    return f"""<!DOCTYPE html><html lang="zh"><head><meta charset="UTF-8"/>
    <style>{get_common_css()}</style></head><body>
    <div class="container">
      <div class="cute-card">
        <div class="header">
          <div class="title">授权信息查询</div>
          <div class="status-badge">
            <div class="status-dot {dot_class}" style="{dot_style}"></div>{status_text}
          </div>
        </div>

        <div class="stats-grid">
          <div class="stat-item">
            <div class="stat-val" style="font-size: 20px; padding-top: 6px;">{group_id}</div>
            <div class="stat-lbl">目标群聊</div>
          </div>
          <div class="stat-item">
            <div class="stat-val" style="font-size: 22px; padding-top: 4px;">{tier}</div>
            <div class="stat-lbl">当前档位</div>
          </div>
          <div class="stat-item">
            <div class="stat-val">{days_value}</div>
            <div class="stat-lbl">{days_label}</div>
          </div>
        </div>

        <div style="margin-top: 32px;">
          <div class="section-title">运行档案</div>
          <div class="log-list">
            <div class="log-item">
               <div class="log-info">
                 <div class="log-model">责任人<span class="token-badge">Owner QQ</span></div>
                 <div class="log-meta">{owner_qq}</div>
               </div>
            </div>
            <div class="log-item">
               <div class="log-info">
                 <div class="log-model">有效期限<span class="token-badge">Expire Time</span></div>
                 <div class="log-meta">{expire_time}</div>
               </div>
            </div>
            <div class="log-item">
               <div class="log-info">
                 <div class="log-model">登记时间<span class="token-badge">Register</span></div>
                 <div class="log-meta">{add_time}</div>
               </div>
            </div>
            <div class="log-item">
               <div class="log-info">
                 <div class="log-model">AI 服务<span class="token-badge">AstrBot</span></div>
                 <div class="log-meta">{ai_text}</div>
               </div>
            </div>
          </div>
        </div>

      </div>
      <div style="text-align: center; color: var(--text-light); font-size: 13px; font-weight: 600;">数据快照时间：{current}</div>
    </div>
    </body></html>"""


def build_list_html(
    target_list: Sequence[PaidRecord],
    active_count: int,
    expired_count: int,
    total_count: int,
    show_title: str,
    now: str | None = None,
) -> str:
    current = now or now_string()
    rows: list[str] = []
    for item in target_list:
        days = get_diff_days(item.expire_time)
        status = "过期" if days < 0 else ("临期" if days <= 3 else "正常")
        badge_bg = (
            "rgba(255, 59, 48, 0.15)"
            if days < 0
            else ("rgba(255, 149, 0, 0.15)" if days <= 3 else "rgba(90, 200, 250, 0.15)")
        )
        badge_color = "#C93429" if days < 0 else ("#B36B00" if days <= 3 else "#007bb5")
        badge_border = (
            "rgba(255, 59, 48, 0.3)"
            if days < 0
            else ("rgba(255, 149, 0, 0.3)" if days <= 3 else "rgba(90, 200, 250, 0.3)")
        )
        ai_text = "已开启" if has_ai_service(item.tier) else "未开启"
        quota_style = "color: #C93429;" if days < 0 else ""
        quota_label = "逾期天数" if days < 0 else "剩余天数"
        rows.append(
            f"""
      <div class="log-item">
         <div class="log-info">
           <div class="log-model">{escape(item.group)}<span class="token-badge" style="background: {badge_bg}; color: {badge_color}; border-color: {badge_border};">{status}</span></div>
           <div class="log-meta">{escape(item.tier)} · AI {ai_text} · 管理: {escape(format_owner_qq(item.owner_qq) or "无")} · {escape(item.expire_time)}</div>
         </div>
         <div class="log-quota">
            <div class="quota-val" style="{quota_style}">{abs(days)}</div>
            <div class="quota-lbl">{quota_label}</div>
         </div>
      </div>"""
        )

    return f"""<!DOCTYPE html><html lang="zh"><head><meta charset="UTF-8"/>
    <style>{get_common_css()}</style></head><body>
    <div class="container">
      <div class="cute-card">
        <div class="header">
          <div class="title">{escape(show_title)}</div>
        </div>

        <div class="stats-grid">
          <div class="stat-item">
            <div class="stat-val">{active_count}</div>
            <div class="stat-lbl">运行中</div>
          </div>
          <div class="stat-item">
            <div class="stat-val" style="color: #C93429;">{expired_count}</div>
            <div class="stat-lbl">已逾期</div>
          </div>
          <div class="stat-item">
            <div class="stat-val">{total_count}</div>
            <div class="stat-lbl">群聊总数</div>
          </div>
        </div>

        <div style="margin-top: 32px;">
          <div class="section-title">明细列表</div>
          <div class="log-list">
            {"".join(rows)}
          </div>
        </div>
      </div>
      <div style="text-align: center; color: var(--text-light); font-size: 13px; font-weight: 600;">系统调度中心 · {current}</div>
    </div>
    </body></html>"""
