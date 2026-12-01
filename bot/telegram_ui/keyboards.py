from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

from bot.db import UserSettings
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


def settings_keyboard(s: UserSettings) -> InlineKeyboardMarkup:
    lang = s.language
    radar_text = t(lang, "btn_toggle_radar_off") if s.market_radar_enabled else t(lang, "btn_toggle_radar_on")
    brief_text = t(lang, "btn_toggle_brief_off") if s.briefing_enabled else t(lang, "btn_toggle_brief_on")
    quiet_text = t(lang, "btn_toggle_quiet_off") if s.quiet_hours else t(lang, "btn_toggle_quiet_on")
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=("· " if s.sensitivity == "scalper" else "") + t(lang, "btn_sens_high"),
                    callback_data="set:sens:scalper",
                ),
                InlineKeyboardButton(
                    text=("· " if s.sensitivity == "trader" else "") + t(lang, "btn_sens_bal"),
                    callback_data="set:sens:trader",
                ),
                InlineKeyboardButton(
                    text=("· " if s.sensitivity == "investor" else "") + t(lang, "btn_sens_low"),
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
