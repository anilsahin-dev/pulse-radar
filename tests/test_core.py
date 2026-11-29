from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from bot.db import AlertRecord, Database, UserSettings, WatchlistItem
from bot.engine.alerts import evaluate_alert, evaluate_anomaly, is_quiet_hours
from bot.engine.nlp import AlertIntent, GreetingIntent, QuoteIntent, parse_user_text
from bot.engine.radar import compute_intensity_score, evaluate_self_calibrating_impact
from bot.i18n import t
from bot.providers.indicators import build_technical_snapshot, compute_atr_pct, compute_return_zscore, compute_rsi
from bot.providers.models import AssetQuote, Candle
from bot.symbols import resolve_symbol


class TestSymbols(unittest.TestCase):
    def test_crypto_bist_us_fx_gold(self) -> None:
        self.assertEqual(resolve_symbol("btc").canonical, "BTCUSDT")
        self.assertEqual(resolve_symbol("btc").market, "crypto")
        self.assertEqual(resolve_symbol("thyao").canonical, "THYAO.IS")
        self.assertEqual(resolve_symbol("thyao").market, "bist")
        self.assertEqual(resolve_symbol("brk.b").provider_symbol, "BRK-B")
        self.assertEqual(resolve_symbol("gram").canonical, "GRAM")
        self.assertEqual(resolve_symbol("dolar").provider_symbol, "USDTRY=X")
        self.assertEqual(resolve_symbol("ons").provider_symbol, "GC=F")
        self.assertEqual(resolve_symbol("aapl").market, "us")


class TestNLP(unittest.TestCase):
    def test_quotes_and_multi_ticker(self) -> None:
        self.assertEqual(parse_user_text("btc"), QuoteIntent(["btc"]))
        self.assertEqual(parse_user_text("gram altın"), QuoteIntent(["GRAM"]))
        self.assertEqual(parse_user_text("dolar kaç tl"), QuoteIntent(["dolar"]))
        self.assertEqual(parse_user_text("btc eth sol"), QuoteIntent(["btc", "eth", "sol"]))
        self.assertEqual(parse_user_text("thyao, asels, garan"), QuoteIntent(["thyao", "asels", "garan"]))

    def test_greetings_and_stop_words(self) -> None:
        self.assertEqual(parse_user_text("selam"), GreetingIntent())
        self.assertIsNone(parse_user_text("tamam"))
        self.assertIsNone(parse_user_text("eyvallah"))
        self.assertIsNone(parse_user_text("p"))

    def test_alerts_and_notes(self) -> None:
        self.assertEqual(
            parse_user_text("btc 95.000 üstü kar al"),
            AlertIntent("btc", "above", 95000.0, note="kar al"),
        )
        self.assertEqual(
            parse_user_text("thyao 280 altı alım yeri"),
            AlertIntent("thyao", "below", 280.0, note="alım yeri"),
        )
        self.assertEqual(
            parse_user_text("sol %5 düşerse uyar"),
            AlertIntent("sol", "pct_down", 5.0, note=""),
        )
        self.assertEqual(
            parse_user_text("eth +4%"),
            AlertIntent("eth", "pct_up", 4.0, note=""),
        )
        self.assertEqual(
            parse_user_text("btc 100000"),
            AlertIntent("btc", "auto", 100000.0, note=""),
        )


class TestIndicatorsAndAlerts(unittest.TestCase):
    def test_indicators(self) -> None:
        candles = [
            Candle(i * 3600, 100 + i, 102 + i, 99 + i, 101 + i, 1000.0 if i < 29 else 3500.0)
            for i in range(30)
        ]
        rsi = compute_rsi([c.close for c in candles], 14)
        atr = compute_atr_pct(candles, 14)
        snap = build_technical_snapshot(candles, "1h")
        self.assertIsNotNone(rsi)
        self.assertGreater(rsi, 70)
        self.assertIsNotNone(atr)
        self.assertGreater(atr, 0)
        self.assertIsNotNone(snap.last_bar_change_pct)
        self.assertGreater(snap.volume_ratio, 2.5)

    def test_alert_evaluation_and_cooldown(self) -> None:
        now = datetime.now(timezone.utc)
        q = AssetQuote("BTCUSDT", "BTC/USDT", "crypto", 96000.0, 4.5, 97000.0, 91000.0, 1e9, "USD", "binance")
        alert = AlertRecord(
            id=1, chat_id=123, symbol="BTCUSDT", market="crypto",
            condition="above", target_value=95000.0, base_price=90000.0,
            note="kar al", active=True, muted_until=None, last_triggered_at=None,
            last_triggered_price=None, cooldown_minutes=30, fail_count=0,
            created_at=now.isoformat(),
        )
        fired, reason = evaluate_alert(alert, q, now)
        self.assertTrue(fired)
        self.assertIn("95000", reason)

        alert.last_triggered_at = (now - timedelta(minutes=5)).isoformat()
        fired2, _ = evaluate_alert(alert, q, now)
        self.assertFalse(fired2)

    def test_fresh_bar_anomaly_and_quiet_hours(self) -> None:
        day_ist = datetime(2026, 11, 28, 14, 0, tzinfo=ZoneInfo("Europe/Istanbul"))
        night_ist = datetime(2026, 11, 28, 3, 0, tzinfo=ZoneInfo("Europe/Istanbul"))
        self.assertFalse(is_quiet_hours("00:00-08:00", day_ist))
        self.assertTrue(is_quiet_hours("00:00-08:00", night_ist))

        # Fresh spike candle -> MUST trigger during day
        candles = [Candle(i * 3600, 100, 101, 99, 100, 1000.0) for i in range(25)]
        candles.append(Candle(25 * 3600, 100, 108, 100, 107, 3000.0))
        snap = build_technical_snapshot(candles, "1h")
        q = AssetQuote("SOLUSDT", "SOL/USDT", "crypto", 107.0, 6.2, 108.0, 100.0, 5e8, "USD", "binance")
        item = WatchlistItem(1, 123, "SOLUSDT", "crypto", None, 0, day_ist.isoformat())
        settings = UserSettings(123, "trader", True, "09:30,18:15", True, True, "00:00-08:00", 30)

        ev = evaluate_anomaly(item, q, snap, settings, day_ist)
        self.assertIsNotNone(ev)
        self.assertEqual(ev.direction, "up")
        # Same spike during quiet hours -> suppressed!
        self.assertIsNone(evaluate_anomaly(item, q, snap, settings, night_ist))

        # Stale 24h move (+8%) but latest candle is completely flat -> MUST NOT trigger!
        flat_candles = [Candle(i * 3600, 108, 108.3, 107.7, 108, 1000.0) for i in range(26)]
        flat_snap = build_technical_snapshot(flat_candles, "1h")
        self.assertIsNone(evaluate_anomaly(item, q, flat_snap, settings, day_ist))

    def test_zscore_intensity_and_i18n(self) -> None:
        # 20 quiet bars (~0.5% moves) followed by a sudden +6% spike bar
        candles = [Candle(i * 3600, 100, 101, 99, 100.5 if i % 2 == 0 else 99.5, 1000.0) for i in range(22)]
        candles.append(Candle(22 * 3600, 100, 107, 100, 106, 3500.0))
        z = compute_return_zscore(candles, 20)
        self.assertIsNotNone(z)
        self.assertGreater(z, 3.0)

        extreme_score = compute_intensity_score(6.0, 2.0, 98.0, 0.85, structural_break=True, move_4h_pct=8.0, decoupled=True)
        mild_score = compute_intensity_score(1.5, 2.0, 60.0, 0.30, structural_break=False, move_4h_pct=0.5, decoupled=False)
        self.assertGreater(extreme_score, 75.0)
        self.assertLess(mild_score, 30.0)

        self.assertIn("Anomaly Radar", t("en", "btn_radar"))
        self.assertIn("Anomali Radarı", t("tr", "btn_radar"))

    def test_self_calibrating_7d_impact_model(self) -> None:
        # 1. Volatile asset (7d P98 ~ 4%) making a 2.5% mid-range bounce -> MUST BE REJECTED!
        noisy_candles = [
            Candle(i * 3600, 100, 104 if i % 4 == 0 else 101, 96 if i % 4 == 2 else 99, 103.5 if i % 4 == 0 else 96.5 if i % 4 == 2 else 100, 1000.0 + (i % 10) * 100)
            for i in range(60)
        ]
        noisy_candles.append(Candle(60 * 3600, 98.0, 100.6, 97.9, 100.4, 1500.0))
        snap_noise = build_technical_snapshot(noisy_candles, "1h")
        self.assertIsNone(evaluate_self_calibrating_impact(snap_noise, for_alert=True))

        # 2. Same asset breaking 7d high with >1.15x P98, strong body, and P98+ volume -> MUST PASS!
        breakout_candles = list(noisy_candles[:-1])
        breakout_candles.append(Candle(60 * 3600, 102.0, 111.5, 101.8, 111.0, 5000.0))
        snap_break = build_technical_snapshot(breakout_candles, "1h")
        res = evaluate_self_calibrating_impact(snap_break, for_alert=True)
        self.assertIsNotNone(res)
        self.assertGreaterEqual(res[3], 70.0)

        # 3. Fakeout wick (huge spike up, closes back near open -> low body_ratio) -> MUST BE REJECTED!
        wick_candles = list(noisy_candles[:-1])
        wick_candles.append(Candle(60 * 3600, 102.0, 112.0, 101.8, 103.0, 5000.0))
        snap_wick = build_technical_snapshot(wick_candles, "1h")
        self.assertIsNone(evaluate_self_calibrating_impact(snap_wick, for_alert=True))


class TestRadarDedup(unittest.IsolatedAsyncioTestCase):
    async def test_persistent_radar_dedup_prevents_spam(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            db = Database(tmp.name)
            await db.init()
            # 1. First time -> allowed
            self.assertTrue(await db.should_send_radar("WLFIUSDT", 0.0170, 1000))
            await db.record_radar_sent("WLFIUSDT", "rsi_extreme", 0.0170, 1000)

            # 2. Same candle -> blocked even if price moves
            self.assertFalse(await db.should_send_radar("WLFIUSDT", 0.0150, 1000))

            # 3. New candle, but price barely changed (< 4%) inside 6h cooldown -> blocked!
            self.assertFalse(await db.should_send_radar("WLFIUSDT", 0.0168, 2000))

            # 4. New candle AND major new move (>= 4% from last alerted price) -> allowed!
            self.assertTrue(await db.should_send_radar("WLFIUSDT", 0.0159, 2000))
            await db.close()


if __name__ == "__main__":
    unittest.main()
