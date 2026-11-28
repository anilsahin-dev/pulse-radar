from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

from bot.db import AlertRecord, UserSettings
from bot.i18n import t

ALL_RADAR_BTNS = {t("tr", "btn_radar"), t("en", "btn_radar")}
ALL_BRIEF_BTNS = {t("tr", "btn_brief"), t("en", "btn_brief")}
ALL_ALERTS_BTNS = {t("tr", "btn_alerts"), t("en", "btn_alerts")}
ALL_SETTINGS_BTNS = {t("tr", "btn_settings"), t("en", "btn_settings")}


def main_reply_keyboard(lang: str = "en") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "btn_radar")), KeyboardButton(text=t(lang, "btn_brief"))],
            [KeyboardButton(text=t(lang, "btn_alerts")), KeyboardButton(text=t(lang, "btn_settings"))],
        ],
        resize_keyboard=True,
        is_persistent=True,
    )


def radar_keyboard(
    active_filter: str,
    top_symbols: list[tuple[str, str]],
    lang: str = "en",
    include_bist: bool = True,
) -> InlineKeyboardMarkup:
    def _tab(key: str, label: str) -> InlineKeyboardButton:
        txt = f"• {label} •" if active_filter == key else label
        return InlineKeyboardButton(text=txt, callback_data=f"radar:tab:{key}")

    row1 = [
        _tab("all", f"🌐 {t(lang, 'm_all')}"),
        _tab("crypto", f"🪙 {t(lang, 'm_crypto')}"),
        _tab("us", f"🇺🇸 {t(lang, 'm_us')}"),
    ]
    row2 = []
    if include_bist:
        row2.append(_tab("bist", f"🇹🇷 {t(lang, 'm_bist')}"))
    row2.append(_tab("fx_gold", f"🛢️ {t(lang, 'm_fx_gold')}"))
    row2.append(InlineKeyboardButton(text=t(lang, "radar_refresh"), callback_data=f"radar:refresh:{active_filter}"))

    rows: list[list[InlineKeyboardButton]] = [row1, row2]
    if top_symbols:
        drill_btns = [
            InlineKeyboardButton(text=f"🔍 {disp.replace('/USDT', '')}", callback_data=f"radar:pick:{sym}")
            for sym, disp in top_symbols[:4]
        ]
        for i in range(0, len(drill_btns), 2):
            rows.append(drill_btns[i : i + 2])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def cockpit_keyboard(lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=t(lang, "radar_refresh"), callback_data="cockpit:refresh"),
                InlineKeyboardButton(text=t(lang, "btn_radar"), callback_data="radar:tab:all"),
            ]
        ]
    )


def alerts_list_keyboard(alerts: list[AlertRecord]) -> InlineKeyboardMarkup | None:
    if not alerts:
        return None
    btns = [
        InlineKeyboardButton(
            text=f"🗑 #{a.id} {a.symbol.replace('USDT', '')}",
            callback_data=f"adel_list:{a.id}",
        )
        for a in alerts[:8]
    ]
    rows = [btns[i : i + 2] for i in range(0, len(btns), 2)]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def quote_keyboard(symbol: str, in_watchlist: bool, lang: str = "en") -> InlineKeyboardMarkup:
    wl_btn = (
        InlineKeyboardButton(text=t(lang, "btn_watch_del"), callback_data=f"wl:del:{symbol}")
        if in_watchlist
        else InlineKeyboardButton(text=t(lang, "btn_watch_add"), callback_data=f"wl:add:{symbol}")
    )
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=t(lang, "btn_up5"), callback_data=f"qa:up5:{symbol}"),
                InlineKeyboardButton(text=t(lang, "btn_dn5"), callback_data=f"qa:dn5:{symbol}"),
            ],
            [
                wl_btn,
                InlineKeyboardButton(text=t(lang, "btn_detail"), callback_data=f"tech:{symbol}"),
            ],
        ]
    )


def alert_triggered_keyboard(
    alert_id: int, symbol: str, is_one_shot: bool = True, lang: str = "en"
) -> InlineKeyboardMarkup:
    if is_one_shot:
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text=t(lang, "btn_reactivate"), callback_data=f"areact:{alert_id}"),
                    InlineKeyboardButton(text=t(lang, "btn_detail"), callback_data=f"tech:{symbol}"),
                ],
                [
                    InlineKeyboardButton(text=t(lang, "btn_up5"), callback_data=f"qa:up5:{symbol}"),
                    InlineKeyboardButton(text=t(lang, "btn_dn5"), callback_data=f"qa:dn5:{symbol}"),
                ],
            ]
        )
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=t(lang, "btn_mute_1h"), callback_data=f"amute:60:{alert_id}"),
                InlineKeyboardButton(text=t(lang, "btn_detail"), callback_data=f"tech:{symbol}"),
            ],
            [
                InlineKeyboardButton(text=t(lang, "btn_del_alert"), callback_data=f"adel:{alert_id}"),
            ],
        ]
    )


def settings_keyboard(s: UserSettings) -> InlineKeyboardMarkup:
    lang = s.language
    radar_text = t(lang, "btn_toggle_radar_off") if s.market_radar_enabled else t(lang, "btn_toggle_radar_on")
    brief_text = t(lang, "btn_toggle_brief_off") if s.briefing_enabled else t(lang, "btn_toggle_brief_on")
    quiet_text = t(lang, "btn_toggle_quiet_off") if s.quiet_hours else t(lang, "btn_toggle_quiet_on")
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=("✅ " if s.sensitivity == "scalper" else "") + t(lang, "btn_sens_high"),
                    callback_data="set:sens:scalper",
                ),
                InlineKeyboardButton(
                    text=("✅ " if s.sensitivity == "trader" else "") + t(lang, "btn_sens_bal"),
                    callback_data="set:sens:trader",
                ),
                InlineKeyboardButton(
                    text=("✅ " if s.sensitivity == "investor" else "") + t(lang, "btn_sens_low"),
                    callback_data="set:sens:investor",
                ),
            ],
            [
                InlineKeyboardButton(text=radar_text, callback_data="set:toggle:radar"),
                InlineKeyboardButton(text=brief_text, callback_data="set:toggle:briefing"),
            ],
            [
                InlineKeyboardButton(text=quiet_text, callback_data="set:toggle:quiet"),
                InlineKeyboardButton(text=t(lang, "btn_lang_switch"), callback_data="set:toggle:lang"),
            ],
        ]
    )
