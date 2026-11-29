from __future__ import annotations

import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

from bot.db import Database
from bot.engine.radar import MarketRadar
from bot.i18n import t
from bot.providers.macro import MacroService, describe_vix
from bot.providers.models import AssetQuote
from bot.providers.price_service import PriceService
from bot.telegram_ui.formatters import fmt_pct, fmt_price, localize_display

PULSE_TR = ("BTC", "GRAM", "BRENT", "USD", "XU100", "SP500")
PULSE_EN = ("BTC", "ONS", "BRENT", "EURUSD", "SP500", "NASDAQ")


async def build_briefing_text(
    db: Database,
    prices: PriceService,
    chat_id: int,
    tz_name: str = "UTC",
    radar: MarketRadar | None = None,
    only_if_noteworthy: bool = False,
) -> str | None:
    settings = await db.get_settings(chat_id)
    lang = settings.language
    now_local = datetime.now(ZoneInfo(tz_name))
    header = f"{t(lang, 'cockpit_title')}  <i>({now_local.strftime('%d.%m.%Y %H:%M')})</i>"

    macro_svc = MacroService(prices)
    radar_inst = radar or MarketRadar(prices)
    pulse_syms = PULSE_TR if lang == "tr" else PULSE_EN

    cached_radar = radar_inst.get_cached_report(max_age_seconds=90)
    radar_coro = (
        asyncio.sleep(0, result=cached_radar)
        if cached_radar is not None
        else radar_inst.scan(include_bist=(lang == "tr"), for_alert=False)
    )

    macro, pulse_quotes, radar_report = await asyncio.gather(
        macro_svc.get_snapshot(),
        asyncio.gather(*(prices.get_quote(s) for s in pulse_syms)),
        radar_coro,
    )

    alerts = await db.list_alerts(chat_id, active_only=True)
    near_alerts: list[tuple] = []
    if alerts:
        a_quotes = await asyncio.gather(*(prices.get_quote(a.symbol) for a in alerts))
        for a, q in zip(alerts, a_quotes):
            if not q or a.condition not in ("above", "below") or q.price <= 0:
                continue
            dist_pct = abs((a.target_value - q.price) / q.price) * 100.0
            if dist_pct <= 3.0:
                near_alerts.append((a, q, dist_pct))

    if only_if_noteworthy:
        noteworthy = False
        if macro.vix and macro.vix.change_pct >= 10.0:
            noteworthy = True
        for q in pulse_quotes:
            if not q:
                continue
            chg = abs(q.change_pct)
            if q.symbol == "BTCUSDT" and chg >= 5.0:
                noteworthy = True
            elif q.symbol in ("GRAM", "XAUUSD", "BRENT") and chg >= 3.0:
                noteworthy = True
            elif q.symbol in ("^GSPC", "^IXIC", "XU100.IS") and chg >= 2.2:
                noteworthy = True
            elif q.symbol in ("USDTRY", "EURUSD") and chg >= 1.5:
                noteworthy = True
        if radar_report and any(it.intensity >= 75.0 for it in radar_report.items):
            noteworthy = True
        if any(dist <= 2.0 for _, _, dist in near_alerts):
            noteworthy = True
        if not noteworthy:
            return None

    parts: list[str] = [header, "━━━━━━━━━━━━━━━━━━━━"]

    # 1. Market Psychology / Macro
    psych_lines: list[str] = [t(lang, "cockpit_psych")]
    if macro.vix:
        psych_lines.append(
            t(
                lang,
                "cockpit_vix",
                val=f"{macro.vix.price:.1f}",
                desc=describe_vix(macro.vix.price, lang),
                pct=fmt_pct(macro.vix.change_pct),
            )
        )
    if macro.crypto_fng_value is not None:
        fng_emoji = "😱" if macro.crypto_fng_value <= 25 else ("🤑" if macro.crypto_fng_value >= 75 else "😐")
        fng_lbl = t(lang, f"fng_{macro.crypto_fng_raw}") if macro.crypto_fng_raw else ""
        psych_lines.append(
            t(lang, "cockpit_fng", emoji=fng_emoji, label=fng_lbl, val=macro.crypto_fng_value)
        )
    if macro.dxy:
        psych_lines.append(t(lang, "cockpit_dxy", val=f"{macro.dxy.price:.2f}", pct=fmt_pct(macro.dxy.change_pct)))
    if macro.us10y:
        psych_lines.append(t(lang, "cockpit_us10y", val=f"{macro.us10y.price:.2f}", pct=fmt_pct(macro.us10y.change_pct)))
    if len(psych_lines) > 1:
        parts.append("\n".join(psych_lines))

    # 2. Core Markets Pulse
    pulse_lines: list[str] = ["\n" + t(lang, "cockpit_markets")]
    for q in pulse_quotes:
        if q:
            disp = localize_display(q, lang)
            pulse_lines.append(f"• <b>{disp}:</b> <code>{fmt_price(q.price, q.currency)}</code> ({fmt_pct(q.change_pct)})")
    parts.append("\n".join(pulse_lines))

    # 3. Top 3 Market Anomalies
    if radar_report and radar_report.items:
        anom_lines = ["\n" + t(lang, "cockpit_anomalies")]
        for it in radar_report.items[:3]:
            q = it.quote
            disp = localize_display(q, lang).replace("/USDT", "")
            lbl = t(lang, it.label_key, **it.label_params)
            anom_lines.append(f"• <b>{disp}:</b> <code>{fmt_price(q.price, q.currency)}</code> ({fmt_pct(q.change_pct)}) — {lbl}")
        parts.append("\n".join(anom_lines))

    # 4. Personal Watchlist
    watchlist = await db.get_watchlist(chat_id)
    if watchlist:
        wl_quotes_raw = await asyncio.gather(*(prices.get_quote(w.symbol) for w in watchlist))
        wl_quotes: list[AssetQuote] = [q for q in wl_quotes_raw if q is not None]
        if wl_quotes:
            wl_lines = ["\n" + t(lang, "cockpit_watchlist", count=len(wl_quotes))]
            for q in sorted(wl_quotes, key=lambda x: x.change_pct, reverse=True)[:6]:
                disp = localize_display(q, lang)
                wl_lines.append(f"• <b>{disp}:</b> <code>{fmt_price(q.price, q.currency)}</code> ({fmt_pct(q.change_pct)})")
            parts.append("\n".join(wl_lines))

    # 5. Approaching Alerts
    if near_alerts:
        near_lines = [
            f"• {'⬆️' if a.condition == 'above' else '⬇️'} <b>{localize_display(q, lang)}</b>: "
            f"{fmt_price(q.price, q.currency)} → {fmt_price(a.target_value, q.currency)} ({dist:.1f}%)"
            for a, q, dist in near_alerts
        ]
        parts.append("\n" + t(lang, "cockpit_near") + "\n" + "\n".join(near_lines))

    return "\n".join(parts)
