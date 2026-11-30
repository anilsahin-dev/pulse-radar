from __future__ import annotations

import asyncio
import html
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message, TelegramObject

from bot.db import Database
from bot.engine.briefing import build_briefing_text
from bot.engine.nlp import AlertIntent, GreetingIntent, QuoteIntent, parse_user_text
from bot.engine.radar import MarketRadar
from bot.i18n import t
from bot.providers.price_service import PriceService
from bot.telegram_ui.formatters import (
    filter_radar_items,
    fmt_pct,
    fmt_price,
    format_alert_condition,
    format_multi_quotes,
    format_quote,
    format_radar_report,
    format_settings,
    localize_display,
)
from bot.telegram_ui.keyboards import (
    ALL_ALERTS_BTNS,
    ALL_BRIEF_BTNS,
    ALL_RADAR_BTNS,
    ALL_SETTINGS_BTNS,
    alerts_list_keyboard,
    cockpit_keyboard,
    main_reply_keyboard,
    quote_keyboard,
    radar_keyboard,
    settings_keyboard,
)


class OwnerOnlyMiddleware(BaseMiddleware):
    def __init__(self, allowed_chat_ids: set[int]) -> None:
        self.allowed_chat_ids = allowed_chat_ids

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if not self.allowed_chat_ids:
            return await handler(event, data)
        chat_id: int | None = None
        user_id: int | None = None
        if isinstance(event, Message):
            chat_id = event.chat.id if event.chat else None
            user_id = event.from_user.id if event.from_user else None
        elif isinstance(event, CallbackQuery):
            chat_id = event.message.chat.id if (event.message and event.message.chat) else None
            user_id = event.from_user.id if event.from_user else None
        if (chat_id not in self.allowed_chat_ids) and (user_id not in self.allowed_chat_ids):
            return None
        return await handler(event, data)


def build_router(
    db: Database,
    prices: PriceService,
    radar: MarketRadar,
    allowed_chat_ids: set[int],
    tz_name: str = "UTC",
    enable_bist: bool = True,
) -> Router:
    router = Router()
    mw = OwnerOnlyMiddleware(allowed_chat_ids)
    router.message.middleware(mw)
    router.callback_query.middleware(mw)

    def _radar_markup(report, active_filter: str, lang: str):
        inc_bist = enable_bist and (lang == "tr")
        visible = filter_radar_items(report, active_filter, include_bist=inc_bist)
        top_syms = [(it.quote.symbol, localize_display(it.quote, lang)) for it in visible[:4]]
        return radar_keyboard(active_filter, top_syms, lang=lang, include_bist=inc_bist)

    async def _send_single_quote(message: Message, raw_symbol: str, with_tech: bool = False) -> None:
        s = await db.get_settings(message.chat.id)
        lang = s.language
        quote = await prices.get_quote(raw_symbol)
        if not quote:
            await message.answer(t(lang, "not_found_single", sym=html.escape(raw_symbol)))
            return
        tech = await prices.get_technicals(quote.symbol, s.sensitivity) if with_tech else None
        in_wl = await db.is_in_watchlist(message.chat.id, quote.symbol)
        await message.answer(
            format_quote(quote, tech, lang=lang),
            reply_markup=quote_keyboard(quote.symbol, in_wl, lang=lang),
        )

    async def _send_multi_quotes(message: Message, raw_symbols: list[str]) -> None:
        s = await db.get_settings(message.chat.id)
        lang = s.language
        results = await asyncio.gather(*(prices.get_quote(sym) for sym in raw_symbols))
        found = [q for q in results if q is not None]
        missing = [sym for sym, q in zip(raw_symbols, results) if q is None]
        if not found:
            await message.answer(t(lang, "not_found_any"))
            return
        if len(found) == 1 and not missing:
            await _send_single_quote(message, found[0].symbol, with_tech=False)
            return
        await message.answer(format_multi_quotes(found, missing, lang=lang))

    async def _create_alert_from_intent(message: Message, intent: AlertIntent) -> None:
        s = await db.get_settings(message.chat.id)
        lang = s.language
        quote = await prices.get_quote(intent.raw_symbol)
        if not quote:
            await message.answer(t(lang, "not_found_single", sym=html.escape(intent.raw_symbol)))
            return
        cond = intent.condition
        if cond == "auto":
            cond = "above" if intent.target_value >= quote.price else "below"
        alert = await db.create_alert(
            chat_id=message.chat.id,
            symbol=quote.symbol,
            market=quote.market,
            condition=cond,
            target_value=intent.target_value,
            base_price=quote.price,
            note=intent.note,
            cooldown_minutes=s.cooldown_minutes,
        )
        note_str = t(lang, "alert_note_line", note=html.escape(alert.note)) if alert.note else ""
        await message.answer(
            t(
                lang,
                "alert_created",
                id=alert.id,
                display=localize_display(quote, lang),
                price=fmt_price(quote.price, quote.currency),
                cond=format_alert_condition(alert, quote.currency),
                note=note_str,
            )
        )

    async def _render_alerts_list(chat_id: int) -> tuple[str, Any]:
        s = await db.get_settings(chat_id)
        lang = s.language
        alerts = await db.list_alerts(chat_id, active_only=True)
        if not alerts:
            return t(lang, "alerts_empty"), None
        lines = [t(lang, "alerts_title", count=len(alerts)), ""]
        for a in alerts:
            curr = "TRY" if a.market == "bist" or a.symbol in ("GRAM", "CEYREK", "USDTRY", "EURTRY", "GBPTRY") else "USD"
            clean_sym = a.symbol.replace("USDT", "").replace(".IS", "")
            note = f" — <i>{html.escape(a.note)}</i>" if a.note else ""
            lines.append(f"• <b>#{a.id} {clean_sym}</b> {format_alert_condition(a, curr)}{note}")
        lines.append("\n" + t(lang, "alerts_del_hint"))
        return "\n".join(lines), alerts_list_keyboard(alerts)

    @router.message(Command("start", "help"))
    async def cmd_start(message: Message) -> None:
        s = await db.get_settings(message.chat.id)
        kb = main_reply_keyboard(s.language) if message.chat.type == "private" else None
        await message.answer(t(s.language, "help_text"), reply_markup=kb)

    @router.message(Command("lang", "dil"))
    async def cmd_lang(message: Message) -> None:
        s = await db.get_settings(message.chat.id)
        new_lang = "en" if s.language == "tr" else "tr"
        await db.update_settings(message.chat.id, language=new_lang)
        await message.answer(t(new_lang, "lang_switched"), reply_markup=main_reply_keyboard(new_lang))

    @router.message(Command("fiyat", "p", "price"))
    async def cmd_price(message: Message) -> None:
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            await message.answer("Example: <code>/price btc eth sol</code>")
            return
        syms = [s.strip() for s in re.split(r"[\s,]+", parts[1].strip()) if s.strip()]
        if len(syms) == 1:
            await _send_single_quote(message, syms[0], with_tech=True)
        else:
            await _send_multi_quotes(message, syms[:8])

    @router.message(Command("anomali", "radar"))
    async def cmd_anomaly_radar(message: Message) -> None:
        s = await db.get_settings(message.chat.id)
        lang = s.language
        inc_bist = enable_bist and (lang == "tr")
        cached = radar.get_cached_report(max_age_seconds=90)
        if cached is not None:
            await message.answer(
                format_radar_report(cached, "all", lang=lang, tz_name=tz_name, include_bist=inc_bist),
                reply_markup=_radar_markup(cached, "all", lang),
            )
            return
        wait_msg = await message.answer(t(lang, "radar_scanning"))
        report = await radar.scan(include_bist=enable_bist, for_alert=False)
        await wait_msg.edit_text(
            format_radar_report(report, "all", lang=lang, tz_name=tz_name, include_bist=inc_bist),
            reply_markup=_radar_markup(report, "all", lang),
        )

    @router.message(Command("alarm", "a"))
    async def cmd_alarm(message: Message) -> None:
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            await message.answer("Example: <code>btc above 95000 take profit</code> / <code>thyao 280 altı alım</code>")
            return
        intent = parse_user_text(parts[1])
        if not isinstance(intent, AlertIntent):
            await message.answer("❌ Could not parse alert. Example: <code>btc above 95000</code>")
            return
        await _create_alert_from_intent(message, intent)

    @router.message(Command("alarmlar", "alerts"))
    async def cmd_alerts(message: Message) -> None:
        text, kb = await _render_alerts_list(message.chat.id)
        await message.answer(text, reply_markup=kb)

    @router.message(Command("sil", "del"))
    async def cmd_delete_alert(message: Message) -> None:
        s = await db.get_settings(message.chat.id)
        parts = (message.text or "").split()
        if len(parts) < 2 or not parts[1].isdigit():
            await message.answer("Usage: <code>/del 3</code>")
            return
        ok = await db.delete_alert(message.chat.id, int(parts[1]))
        await message.answer(t(s.language, "alert_deleted") if ok else "❌ Not found.")

    @router.message(Command("izle", "watch"))
    async def cmd_watch(message: Message) -> None:
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            await message.answer("Usage: <code>/watch btc eth nvda</code>")
            return
        s = await db.get_settings(message.chat.id)
        syms = [x.strip() for x in re.split(r"[\s,]+", parts[1].strip()) if x.strip()][:8]
        added: list[str] = []
        for sym in syms:
            q = await prices.get_quote(sym)
            if q and await db.add_watchlist(message.chat.id, q.symbol, q.market):
                added.append(localize_display(q, s.language))
        await message.answer("⭐ " + (", ".join(added) if added else "Already watching / not found."))

    @router.message(Command("cikar", "unwatch"))
    async def cmd_unwatch(message: Message) -> None:
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            return
        q = await prices.get_quote(parts[1].strip())
        sym = q.symbol if q else parts[1].strip().upper()
        ok = await db.remove_watchlist(message.chat.id, sym)
        await message.answer(f"🗑 <code>{sym}</code>" if ok else "❌ Not found.")

    @router.message(Command("liste", "watchlist"))
    async def cmd_watchlist(message: Message) -> None:
        s = await db.get_settings(message.chat.id)
        items = await db.get_watchlist(message.chat.id)
        if not items:
            await message.answer("👀 Watchlist is empty. Use <code>/watch btc nvda</code>.")
            return
        quotes = await asyncio.gather(*(prices.get_quote(w.symbol) for w in items))
        lines = [t(s.language, "cockpit_watchlist", count=len(items)), ""]
        for w, q in zip(items, quotes):
            if q:
                lines.append(f"• <b>{localize_display(q, s.language)}:</b> {fmt_price(q.price, q.currency)} ({fmt_pct(q.change_pct)})")
        await message.answer("\n".join(lines))

    @router.message(Command("ozet", "brief", "pulse"))
    async def cmd_briefing(message: Message) -> None:
        s = await db.get_settings(message.chat.id)
        text = await build_briefing_text(db, prices, message.chat.id, tz_name=tz_name, radar=radar)
        await message.answer(text, reply_markup=cockpit_keyboard(s.language))

    @router.message(Command("ayarlar", "settings"))
    async def cmd_settings(message: Message) -> None:
        s = await db.get_settings(message.chat.id)
        await message.answer(format_settings(s), reply_markup=settings_keyboard(s))

    # --- Callback Queries ---
    @router.callback_query(F.data == "cockpit:refresh")
    async def cb_cockpit_refresh(cb: CallbackQuery) -> None:
        if not cb.message:
            return
        s = await db.get_settings(cb.message.chat.id)
        await cb.answer(t(s.language, "radar_refreshing"))
        text = await build_briefing_text(db, prices, cb.message.chat.id, tz_name=tz_name, radar=radar)
        try:
            await cb.message.edit_text(text, reply_markup=cockpit_keyboard(s.language))
        except Exception:
            pass

    @router.callback_query(F.data.startswith("radar:"))
    async def cb_radar(cb: CallbackQuery) -> None:
        if not cb.message:
            return
        s = await db.get_settings(cb.message.chat.id)
        lang = s.language
        inc_bist = enable_bist and (lang == "tr")
        _, action, arg = (cb.data or "").split(":", 2)
        if action == "pick":
            await cb.answer()
            await _send_single_quote(cb.message, arg, with_tech=True)
            return
        if action == "refresh":
            await cb.answer(t(lang, "radar_refreshing"))
            report = await radar.scan(include_bist=enable_bist, for_alert=False)
            try:
                await cb.message.edit_text(
                    format_radar_report(report, arg, lang=lang, tz_name=tz_name, include_bist=inc_bist),
                    reply_markup=_radar_markup(report, arg, lang),
                )
            except Exception:
                pass
            return
        if action == "tab":
            report = radar.get_cached_report(max_age_seconds=180)
            if report is None:
                await cb.answer(t(lang, "radar_scanning"))
                report = await radar.scan(include_bist=enable_bist, for_alert=False)
            else:
                await cb.answer()
            try:
                await cb.message.edit_text(
                    format_radar_report(report, arg, lang=lang, tz_name=tz_name, include_bist=inc_bist),
                    reply_markup=_radar_markup(report, arg, lang),
                )
            except Exception:
                pass
            return

    @router.callback_query(F.data.startswith("tech:"))
    async def cb_tech(cb: CallbackQuery) -> None:
        sym = (cb.data or "").split(":", 1)[1]
        if not cb.message:
            return
        s = await db.get_settings(cb.message.chat.id)
        quote = await prices.get_quote(sym)
        if not quote:
            await cb.answer("Error", show_alert=True)
            return
        tech = await prices.get_technicals(quote.symbol, s.sensitivity)
        in_wl = await db.is_in_watchlist(cb.message.chat.id, quote.symbol)
        await cb.message.edit_text(
            format_quote(quote, tech, lang=s.language),
            reply_markup=quote_keyboard(quote.symbol, in_wl, lang=s.language),
        )
        await cb.answer("✅")

    @router.callback_query(F.data.startswith("wl:"))
    async def cb_watchlist(cb: CallbackQuery) -> None:
        _, action, sym = (cb.data or "").split(":", 2)
        if not cb.message:
            return
        chat_id = cb.message.chat.id
        s = await db.get_settings(chat_id)
        quote = await prices.get_quote(sym)
        if action == "add" and quote:
            await db.add_watchlist(chat_id, quote.symbol, quote.market)
            await cb.answer("⭐")
            await cb.message.edit_reply_markup(reply_markup=quote_keyboard(quote.symbol, True, lang=s.language))
        elif action == "del":
            await db.remove_watchlist(chat_id, sym)
            await cb.answer("🗑")
            await cb.message.edit_reply_markup(reply_markup=quote_keyboard(sym, False, lang=s.language))

    @router.callback_query(F.data.startswith("qa:"))
    async def cb_quick_alert(cb: CallbackQuery) -> None:
        _, kind, sym = (cb.data or "").split(":", 2)
        if not cb.message:
            return
        quote = await prices.get_quote(sym)
        if not quote:
            await cb.answer("Error", show_alert=True)
            return
        cond = "above" if kind == "up5" else "below"
        target = round(quote.price * (1.05 if kind == "up5" else 0.95), 6 if quote.price < 1 else 2)
        s = await db.get_settings(cb.message.chat.id)
        alert = await db.create_alert(
            chat_id=cb.message.chat.id,
            symbol=quote.symbol,
            market=quote.market,
            condition=cond,
            target_value=target,
            base_price=quote.price,
            cooldown_minutes=s.cooldown_minutes,
        )
        await cb.answer(f"#{alert.id} → {fmt_price(target, quote.currency)}")

    @router.callback_query(F.data.startswith("areact:"))
    async def cb_reactivate_alert(cb: CallbackQuery) -> None:
        aid = int((cb.data or "").split(":", 1)[1])
        if not cb.message:
            return
        s = await db.get_settings(cb.message.chat.id)
        ok = await db.reactivate_alert(cb.message.chat.id, aid)
        await cb.answer(t(s.language, "alert_reactivated") if ok else "❌")

    @router.callback_query(F.data.startswith("amute:"))
    async def cb_mute_alert(cb: CallbackQuery) -> None:
        _, mins_s, aid_s = (cb.data or "").split(":", 2)
        if not cb.message:
            return
        s = await db.get_settings(cb.message.chat.id)
        until = (datetime.now(timezone.utc) + timedelta(minutes=int(mins_s))).isoformat()
        await db.mute_alert(cb.message.chat.id, int(aid_s), until)
        await cb.answer(t(s.language, "alert_muted", mins=mins_s))

    @router.callback_query(F.data.startswith("adel:"))
    async def cb_del_alert(cb: CallbackQuery) -> None:
        aid = int((cb.data or "").split(":", 1)[1])
        if not cb.message:
            return
        s = await db.get_settings(cb.message.chat.id)
        await db.delete_alert(cb.message.chat.id, aid)
        await cb.answer(t(s.language, "alert_deleted"))

    @router.callback_query(F.data.startswith("adel_list:"))
    async def cb_del_alert_from_list(cb: CallbackQuery) -> None:
        aid = int((cb.data or "").split(":", 1)[1])
        if not cb.message:
            return
        s = await db.get_settings(cb.message.chat.id)
        await db.delete_alert(cb.message.chat.id, aid)
        text, kb = await _render_alerts_list(cb.message.chat.id)
        await cb.message.edit_text(text, reply_markup=kb)
        await cb.answer(t(s.language, "alert_deleted"))

    @router.callback_query(F.data.startswith("set:"))
    async def cb_settings(cb: CallbackQuery) -> None:
        if not cb.message:
            return
        chat_id = cb.message.chat.id
        parts = (cb.data or "").split(":")
        s = await db.get_settings(chat_id)
        switched_lang = False
        if parts[1] == "sens":
            s = await db.update_settings(chat_id, sensitivity=parts[2])
        elif parts[1] == "toggle":
            if parts[2] == "radar":
                s = await db.update_settings(chat_id, market_radar_enabled=not s.market_radar_enabled)
            elif parts[2] == "briefing":
                s = await db.update_settings(chat_id, briefing_enabled=not s.briefing_enabled)
            elif parts[2] == "quiet":
                new_q = "" if s.quiet_hours else "00:00-08:00"
                s = await db.update_settings(chat_id, quiet_hours=new_q)
            elif parts[2] == "lang":
                new_lang = "en" if s.language == "tr" else "tr"
                s = await db.update_settings(chat_id, language=new_lang)
                switched_lang = True
        await cb.message.edit_text(format_settings(s), reply_markup=settings_keyboard(s))
        if switched_lang:
            await cb.answer(t(s.language, "lang_switched"))
            await cb.message.answer(t(s.language, "lang_switched"), reply_markup=main_reply_keyboard(s.language))
        else:
            await cb.answer(t(s.language, "saved"))

    # --- Persistent Bottom Menu Buttons (EN + TR) ---
    @router.message(F.text.in_(ALL_RADAR_BTNS))
    async def btn_radar(message: Message) -> None:
        await cmd_anomaly_radar(message)

    @router.message(F.text.in_(ALL_BRIEF_BTNS))
    async def btn_brief(message: Message) -> None:
        await cmd_briefing(message)

    @router.message(F.text.in_(ALL_ALERTS_BTNS))
    async def btn_alerts(message: Message) -> None:
        await cmd_alerts(message)

    @router.message(F.text.in_(ALL_SETTINGS_BTNS))
    async def btn_settings(message: Message) -> None:
        await cmd_settings(message)

    # --- Free-text Smart Handler ---
    @router.message(F.text)
    async def on_free_text(message: Message) -> None:
        intent = parse_user_text(message.text or "")
        if isinstance(intent, GreetingIntent):
            s = await db.get_settings(message.chat.id)
            kb = main_reply_keyboard(s.language) if message.chat.type == "private" else None
            await message.answer(t(s.language, "help_text"), reply_markup=kb)
        elif isinstance(intent, QuoteIntent):
            if len(intent.raw_symbols) == 1:
                await _send_single_quote(message, intent.raw_symbols[0], with_tech=False)
            else:
                await _send_multi_quotes(message, intent.raw_symbols)
        elif isinstance(intent, AlertIntent):
            await _create_alert_from_intent(message, intent)

    return router
