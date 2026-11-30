from __future__ import annotations

import html
from datetime import datetime
from zoneinfo import ZoneInfo

from bot.db import AlertRecord, UserSettings
from bot.engine.alerts import AnomalyEvent, TriggeredAlertEvent
from bot.engine.radar import MarketAnomalyItem, MarketRadarReport
from bot.i18n import t
from bot.providers.models import AssetQuote, TechnicalSnapshot

DISPLAY_EN_MAP = {
    "GRAM": "Gram Gold (TRY)",
    "CEYREK": "Quarter Gold (TRY)",
    "XAUUSD": "Gold (oz)",
    "XAGUSD": "Silver (oz)",
    "BRENT": "Brent Oil",
    "WTI": "Crude Oil (WTI)",
    "NATGAS": "Natural Gas",
    "COPPER": "Copper",
    "^VIX": "Fear Index (VIX)",
    "DX-Y.NYB": "US Dollar Index (DXY)",
    "^TNX": "US 10Y Yield",
}


def localize_display(quote: AssetQuote, lang: str = "en") -> str:
    if lang == "en" and quote.symbol in DISPLAY_EN_MAP:
        return DISPLAY_EN_MAP[quote.symbol]
    return quote.display.replace("/USDT", "")


def fmt_price(price: float, currency: str = "USD") -> str:
    sym = "₺" if currency == "TRY" else ("$" if currency == "USD" else f"{currency} ")
    if price >= 1000:
        num = f"{price:,.2f}"
    elif price >= 1:
        num = f"{price:,.3f}".rstrip("0").rstrip(".")
        if "." not in num:
            num += ".00"
        elif len(num.split(".")[1]) == 1:
            num += "0"
    elif price >= 0.01:
        num = f"{price:.4f}"
    else:
        num = f"{price:.6f}"
    return f"{num} {sym}" if currency == "TRY" else f"{sym}{num}"


def fmt_pct(pct: float) -> str:
    emoji = "🟢" if pct > 0 else ("🔴" if pct < 0 else "⚪")
    sign = "+" if pct > 0 else ""
    return f"{emoji} {sign}{pct:.2f}%"


def fmt_volume(vol: float | None, currency: str) -> str:
    if vol is None or vol <= 0:
        return "-"
    prefix = "$" if currency == "USD" else ""
    if vol >= 1_000_000_000:
        return f"{prefix}{vol / 1_000_000_000:.2f}B"
    if vol >= 1_000_000:
        return f"{prefix}{vol / 1_000_000:.2f}M"
    if vol >= 1_000:
        return f"{prefix}{vol / 1_000:.1f}K"
    return f"{prefix}{vol:.0f}"


def _range_bar(low: float, high: float, price: float, width: int = 8) -> str:
    if high <= low:
        return "━" * width
    ratio = max(0.0, min(1.0, (price - low) / (high - low)))
    pos = int(round(ratio * (width - 1)))
    return "━" * pos + "●" + "━" * (width - 1 - pos)


def format_quote(quote: AssetQuote, tech: TechnicalSnapshot | None = None, lang: str = "en") -> str:
    badge = t(lang, f"sec_{quote.market}")
    disp = localize_display(quote, lang)
    lines = [
        f"<b>{disp}</b>  <i>({badge})</i>",
        f"{t(lang, 'price_label')}: <b>{fmt_price(quote.price, quote.currency)}</b>  {fmt_pct(quote.change_pct)}",
    ]
    if quote.low_24h and quote.high_24h and quote.high_24h > quote.low_24h:
        bar = _range_bar(quote.low_24h, quote.high_24h, quote.price)
        lines.append(
            f"{t(lang, 'range_label')}: {fmt_price(quote.low_24h, quote.currency)} {bar} {fmt_price(quote.high_24h, quote.currency)}"
        )
    if quote.volume_24h:
        lines.append(f"{t(lang, 'volume_label')}: {fmt_volume(quote.volume_24h, quote.currency)}")

    if tech:
        trend_txt = t(lang, f"trend_{tech.trend_code}")
        summary_parts: list[str] = [f"{t(lang, 'trend_label')}: <b>{trend_txt}</b>"]
        if tech.rsi_14 is not None:
            if tech.rsi_14 >= 72:
                summary_parts.append(t(lang, "zone_overbought"))
            elif tech.rsi_14 <= 28:
                summary_parts.append(t(lang, "zone_oversold"))
        if tech.volume_ratio is not None and tech.volume_ratio >= 1.8:
            summary_parts.append(t(lang, "vol_spike_txt", vol=f"{tech.volume_ratio:.1f}"))
        lines.append("")
        lines.append(" • ".join(summary_parts))
        if tech.support and tech.resistance:
            lines.append(
                f"{t(lang, 'sr_label')}: {fmt_price(tech.support, quote.currency)} – {fmt_price(tech.resistance, quote.currency)}"
            )

    return "\n".join(lines)


def format_multi_quotes(quotes: list[AssetQuote], missing: list[str], lang: str = "en") -> str:
    lines = [t(lang, "multi_title", count=len(quotes)), ""]
    for q in quotes:
        disp = localize_display(q, lang)
        dot = "🟢" if q.change_pct > 0 else ("🔴" if q.change_pct < 0 else "⚪")
        sign = "+" if q.change_pct > 0 else ""
        lines.append(f"{dot} <b>{disp}</b>  <b>{fmt_price(q.price, q.currency)}</b>  ({sign}{q.change_pct:.2f}%)")
    if missing:
        lines.append("\n" + t(lang, "not_found_list", items=", ".join(missing)))
    return "\n".join(lines)


def format_alert_condition(alert: AlertRecord, currency: str = "USD") -> str:
    if alert.condition == "above":
        return f"⬆️ ≥ {fmt_price(alert.target_value, currency)}"
    if alert.condition == "below":
        return f"⬇️ ≤ {fmt_price(alert.target_value, currency)}"
    if alert.condition == "pct_up":
        return f"📈 +{alert.target_value:g}% ({fmt_price(alert.base_price, currency)})"
    if alert.condition == "pct_down":
        return f"📉 -{alert.target_value:g}% ({fmt_price(alert.base_price, currency)})"
    return f"↕️ ±{alert.target_value:g}% ({fmt_price(alert.base_price, currency)})"


def format_triggered_alert(event: TriggeredAlertEvent, lang: str = "en") -> str:
    q = event.quote
    a = event.alert
    note = t(lang, "alert_note_line", note=html.escape(a.note)) if a.note else ""
    return t(
        lang,
        "alert_triggered",
        id=a.id,
        display=localize_display(q, lang),
        price=fmt_price(q.price, q.currency),
        pct=fmt_pct(q.change_pct),
        cond=format_alert_condition(a, q.currency),
        reason=event.reason,
        note=note,
    )


def format_anomaly_single(event: AnomalyEvent, lang: str = "en") -> str:
    q = event.quote
    vol_str = (
        f" • {t(lang, 'vol_spike_txt', vol=f'{event.tech.volume_ratio:.1f}')}"
        if event.tech.volume_ratio and event.tech.volume_ratio >= 1.6
        else ""
    )
    title = (
        ("🚀 <b>SERT YÜKSELİŞ</b>" if lang == "tr" else "🚀 <b>SHARP RALLY</b>")
        if event.direction == "up"
        else ("⚠️ <b>SERT DÜŞÜŞ</b>" if lang == "tr" else "⚠️ <b>SHARP DROP</b>")
    )
    return (
        f"{title}\n\n"
        f"<b>{localize_display(q, lang)}</b>: <b>{fmt_price(q.price, q.currency)}</b> ({fmt_pct(q.change_pct)})\n"
        f"⚡ <b>{event.bar_move_pct:+.1f}%</b>{vol_str}"
    )


def format_anomaly_wave(events: list[AnomalyEvent], direction: str, lang: str = "en") -> str:
    if lang == "tr":
        header = "🌊 <b>PİYASA GENELİ YÜKSELİŞ DALGASI</b>" if direction == "up" else "🌊 <b>PİYASA GENELİ SATIŞ DALGASI</b>"
        sub = f"<i>{len(events)} varlık aynı yönde sert hareket etti:</i>\n"
    else:
        header = "🌊 <b>BROAD RALLY WAVE</b>" if direction == "up" else "🌊 <b>BROAD SELL-OFF WAVE</b>"
        sub = f"<i>{len(events)} tracked assets moved sharply together:</i>\n"
    lines = [header, sub]
    for ev in sorted(events, key=lambda e: abs(e.bar_move_pct), reverse=True):
        q = ev.quote
        lines.append(
            f"• <b>{localize_display(q, lang)}:</b> {fmt_price(q.price, q.currency)} ({ev.bar_move_pct:+.1f}%)"
        )
    return "\n".join(lines)


RADAR_SECTION_ORDER = ("crypto", "us", "bist", "fx_gold")


def _severity_badge(intensity: float, lang: str) -> str:
    if intensity >= 75:
        return t(lang, "sev_extreme")
    if intensity >= 50:
        return t(lang, "sev_strong")
    return t(lang, "sev_notable")


def filter_radar_items(
    report: MarketRadarReport, market_filter: str = "all", include_bist: bool = True
) -> list[MarketAnomalyItem]:
    pool = [it for it in report.items if include_bist or it.quote.market != "bist"]
    if market_filter == "all":
        selected: list[MarketAnomalyItem] = []
        counts: dict[str, int] = {}
        for it in pool:
            m = it.quote.market
            if counts.get(m, 0) < 3:
                selected.append(it)
                counts[m] = counts.get(m, 0) + 1
            if len(selected) >= 8:
                break
        return selected
    return [it for it in pool if it.quote.market == market_filter][:8]


def format_radar_report(
    report: MarketRadarReport,
    market_filter: str = "all",
    lang: str = "en",
    tz_name: str = "UTC",
    include_bist: bool = True,
) -> str:
    now_str = datetime.now(ZoneInfo(tz_name)).strftime("%H:%M")
    filter_title = t(lang, f"m_{market_filter}")
    lines = [
        f"{t(lang, 'radar_title')}  •  <i>{filter_title} ({now_str})</i>",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    if report.regime_shock_key and market_filter in ("all", "crypto"):
        lines.append(t(lang, report.regime_shock_key, **report.regime_shock_params))
        lines.append("")

    visible = filter_radar_items(report, market_filter, include_bist=include_bist)
    if not visible:
        lines.append(t(lang, "radar_calm"))
        return "\n".join(lines)

    grouped: dict[str, list[MarketAnomalyItem]] = {}
    for it in visible:
        grouped.setdefault(it.quote.market, []).append(it)

    for m_key in RADAR_SECTION_ORDER:
        section_items = grouped.get(m_key)
        if not section_items:
            continue
        lines.append(f"<b>{t(lang, f'sec_{m_key}')}</b>  <i>({len(section_items)})</i>")
        for it in section_items:
            q = it.quote
            dot = "🟢" if q.change_pct >= 0 else "🔴"
            sign = "+" if q.change_pct > 0 else ""
            short_name = localize_display(q, lang).replace("/USDT", "")
            sev = _severity_badge(it.intensity, lang)
            lbl = t(lang, it.label_key, **it.label_params)
            lines.append(
                f"{dot} <b>{short_name}</b>  {fmt_price(q.price, q.currency)}  <b>{sign}{q.change_pct:.1f}%</b>  <i>[{sev}]</i>\n"
                f"   ↳ {lbl}"
            )
            if it.headline:
                lines.append(f"   📰 <i>{html.escape(it.headline)}</i>")
        lines.append("")

    lines.append(t(lang, "radar_footer"))
    return "\n".join(lines).strip()


def format_settings(s: UserSettings) -> str:
    lang = s.language
    sens = t(lang, f"sens_{s.sensitivity}")
    radar = t(lang, "on") if s.market_radar_enabled else t(lang, "off")
    brief = f"{t(lang, 'on')} ({s.briefing_hours})" if s.briefing_enabled else t(lang, "off")
    quiet = f"🌙 {s.quiet_hours}" if s.quiet_hours else t(lang, "off")
    return "\n".join([
        t(lang, "settings_title"),
        "",
        t(lang, "set_sens_lbl", val=sens),
        t(lang, "set_radar_lbl", val=radar),
        t(lang, "set_quiet_lbl", val=quiet),
        t(lang, "set_brief_lbl", val=brief),
        t(lang, "set_lang_lbl"),
    ])
