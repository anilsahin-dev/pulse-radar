from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from bot.db import Database
from bot.market_hours import is_market_open
from bot.providers.indicators import build_technical_snapshot
from bot.providers.models import AssetQuote, TechnicalSnapshot
from bot.providers.price_service import PriceService
from bot.symbols import ResolvedSymbol, resolve_symbol

BIST_LEADERS = (
    "THYAO", "ASELS", "GARAN", "AKBNK", "ISCTR", "KCHOL", "TUPRS",
    "BIMAS", "EREGL", "SISE", "FROTO", "PGSUS", "TCELL", "SASA", "ASTOR",
)

COMMODITY_FX_LEADERS = ("GRAM", "ONS", "GUMUS", "BRENT", "WTI", "DOGALGAZ", "BAKIR", "USDTRY")

# Asset-nature tiers for crypto (meme/high-beta coins need much larger moves than BTC/ETH!)
CRYPTO_MAJORS = {"BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT"}
CRYPTO_MEME_HIGH_BETA = {
    "PEPEUSDT", "DOGEUSDT", "SHIBUSDT", "WIFUSDT", "BONKUSDT", "FLOKIUSDT",
    "TRUMPUSDT", "PUMPUSDT", "WLFIUSDT", "FARTCOINUSDT", "PENGUUSDT", "MEMEUSDT",
    "BOMEUSDT", "NEIROUSDT", "TURBOUSDT", "1000PEPEUSDT", "1000SHIBUSDT",
}

SENSITIVITY_PUSH_FLOOR = {
    "scalper": 55.0,
    "trader": 68.0,
    "investor": 80.0,
}


def crypto_bar_thresholds(symbol: str) -> tuple[float, float, float]:
    """Return (min_1h_pct, min_vol_ratio, min_24h_or_breakout_pct) tailored to asset nature."""
    if symbol in CRYPTO_MAJORS:
        return 3.5, 2.5, 3.5
    if symbol in CRYPTO_MEME_HIGH_BETA:
        return 8.0, 3.0, 8.0
    return 5.5, 3.0, 5.0


def is_range_breakout(price: float, support: float | None, resistance: float | None) -> bool:
    """Return True if price is testing/breaking its 20-bar high or low (not bouncing in dead middle)."""
    if not support or not resistance or resistance <= support:
        return True
    rng = resistance - support
    return price >= (resistance - rng * 0.12) or price <= (support + rng * 0.12)

# English search queries for commodities so Yahoo News returns relevant headlines
NEWS_QUERY_MAP = {
    "GRAM": "gold price",
    "XAUUSD": "gold price",
    "XAGUSD": "silver price",
    "BRENT": "brent crude oil",
    "WTI": "crude oil price",
    "NATGAS": "natural gas price",
    "COPPER": "copper price",
    "USDTRY": "turkish lira dollar",
    "^VIX": "VIX stock market volatility",
}


def compute_intensity_score(
    abs_move_pct: float,
    atr_pct: float | None,
    vol_ratio: float | None,
    zscore: float | None,
    rsi: float | None,
    decoupled: bool = False,
) -> float:
    """Compute a normalized 0-100 statistical anomaly intensity score across all asset classes."""
    score = 0.0
    # 1. Statistical rarity (Z-Score of latest bar return, up to 35 pts)
    if zscore is not None:
        score += min(35.0, max(0.0, (abs(zscore) - 1.5) * 14.0))
    # 2. Volatility-adjusted move (ATR multiple, up to 30 pts)
    atr = atr_pct if (atr_pct and atr_pct > 0.1) else 1.5
    atr_mult = abs_move_pct / atr
    score += min(30.0, max(0.0, (atr_mult - 1.0) * 12.0))
    # 3. Volume confirmation (up to 25 pts)
    if vol_ratio is not None and vol_ratio > 1.2:
        score += min(25.0, (vol_ratio - 1.2) * 10.0)
    # 4. RSI extremity (up to 15 pts)
    if rsi is not None and (rsi <= 26 or rsi >= 76):
        score += min(15.0, (abs(rsi - 50.0) - 24.0) * 0.75)
    # 5. Decoupling bonus (moving independently of market leader)
    if decoupled:
        score += 12.0
    # 6. Large absolute move floor (e.g. >10% daily move on active US stock)
    score = max(score, min(85.0, abs_move_pct * 4.2))
    return round(min(100.0, score), 1)


@dataclass
class MarketAnomalyItem:
    quote: AssetQuote
    tech: TechnicalSnapshot
    kind: str            # "shock", "decouple", "volume", "rsi_extreme", "macro"
    label_key: str       # i18n key
    label_params: dict[str, Any] = field(default_factory=dict)
    intensity: float = 50.0  # 0-100 normalized severity score
    headline: str | None = None


@dataclass
class MarketRadarReport:
    btc_1h_pct: float | None
    breadth_up: int
    breadth_down: int
    total_scanned: int
    regime_shock_key: str | None = None
    regime_shock_params: dict[str, Any] = field(default_factory=dict)
    items: list[MarketAnomalyItem] = field(default_factory=list)


class MarketRadar:
    """Autonomous multi-asset statistical anomaly radar (Crypto + US Most Actives + Commodities + BIST + VIX)."""

    def __init__(self, prices: PriceService, db: Database | None = None, cooldown_seconds: int = 21600) -> None:
        self.prices = prices
        self.db = db
        self._cooldown = cooldown_seconds
        self._last_sent: dict[str, float] = {}
        self._last_report: tuple[float, MarketRadarReport] | None = None

    def get_cached_report(self, max_age_seconds: int = 120) -> MarketRadarReport | None:
        if self._last_report and (time.monotonic() - self._last_report[0]) <= max_age_seconds:
            return self._last_report[1]
        return None

    async def should_alert_item(self, symbol: str, price: float, candle_ts: int, cooldown_override: int | None = None) -> bool:
        cd = cooldown_override or self._cooldown
        if self.db is not None:
            return await self.db.should_send_radar(symbol, price, candle_ts, cooldown_seconds=cd)
        last = self._last_sent.get(symbol)
        return last is None or (time.monotonic() - last) >= cd

    async def mark_sent(self, symbol: str, kind: str = "anomaly", price: float = 0.0, candle_ts: int = 0) -> None:
        self._last_sent[symbol] = time.monotonic()
        if self.db is not None:
            await self.db.record_radar_sent(symbol, kind, price, candle_ts)

    async def scan(self, include_bist: bool = True, for_alert: bool = False) -> MarketRadarReport:
        top_crypto = await self.prices.binance.get_top_usdt_tickers(min_quote_volume_usd=10_000_000.0, limit=40)

        async def _analyze_crypto(q: AssetQuote) -> tuple[AssetQuote, TechnicalSnapshot | None]:
            res = ResolvedSymbol(q.symbol, q.display, "crypto", q.symbol, "USD")
            candles = await self.prices.binance.get_candles(res, interval="1h", limit=35)
            snap = build_technical_snapshot(candles, "1h") if len(candles) >= 16 else None
            return q, snap

        crypto_results = await asyncio.gather(*(_analyze_crypto(q) for q in top_crypto))

        btc_1h: float | None = None
        breadth_up = 0
        breadth_down = 0
        items: list[MarketAnomalyItem] = []

        for q, snap in crypto_results:
            if not snap or snap.last_bar_change_pct is None:
                continue
            bar_chg = snap.last_bar_change_pct
            if q.symbol == "BTCUSDT":
                btc_1h = bar_chg
            if bar_chg >= 1.5:
                breadth_up += 1
            elif bar_chg <= -1.5:
                breadth_down += 1

        total = len(crypto_results)
        shock_key: str | None = None
        shock_params: dict[str, Any] = {}
        if total >= 10:
            btc_s = f"{btc_1h:+.1f}%" if btc_1h is not None else "-"
            if (btc_1h is not None and btc_1h <= -2.5) or breadth_down >= int(total * 0.55):
                shock_key = "radar_shock_down"
                shock_params = {"btc": btc_s, "total": total, "count": breadth_down}
            elif (btc_1h is not None and btc_1h >= 2.5) or breadth_up >= int(total * 0.55):
                shock_key = "radar_shock_up"
                shock_params = {"btc": btc_s, "total": total, "count": breadth_up}

        # 1. Crypto anomalies (asset-nature aware!)
        btc_calm = btc_1h is not None and abs(btc_1h) < 1.0
        for q, snap in crypto_results:
            if not snap or snap.last_bar_change_pct is None:
                continue
            if for_alert and not await self.should_alert_item(q.symbol, q.price, snap.last_candle_ts):
                continue
            bar_chg = snap.last_bar_change_pct
            abs_bar = abs(bar_chg)
            abs_24h = abs(q.change_pct)
            atr = snap.atr_14_pct or 1.5
            vol = snap.volume_ratio or 1.0
            rsi = snap.rsi_14
            z = snap.return_zscore

            min_1h, min_vol, min_24h = crypto_bar_thresholds(q.symbol)
            breakout = is_range_breakout(q.price, snap.support, snap.resistance)

            # For autonomous push alerts, ignore tiny bounces inside a flat 20-bar range!
            if for_alert and abs_24h < min_24h and not breakout:
                continue

            # Effective thresholds: stricter for push alerts, slightly looser for manual radar view
            eff_1h = min_1h if for_alert else (min_1h * 0.7)
            eff_vol = min_vol if for_alert else max(2.0, min_vol * 0.75)

            is_stat_shock = (abs_bar >= max(eff_1h, atr * 2.3) and vol >= eff_vol) or (
                z is not None and abs(z) >= 3.5 and abs_bar >= eff_1h and vol >= eff_vol
            )
            if is_stat_shock:
                key = "radar_lbl_shock_up" if bar_chg > 0 else "radar_lbl_shock_down"
                intensity = compute_intensity_score(abs_bar, atr, vol, z, rsi)
                items.append(MarketAnomalyItem(q, snap, "shock", key, {"vol": f"{vol:.1f}", "chg": f"{bar_chg:+.1f}%"}, intensity))
            elif btc_calm and q.symbol != "BTCUSDT" and abs_bar >= max(eff_1h, 4.5) and vol >= eff_vol:
                key = "radar_lbl_decouple_up" if bar_chg > 0 else "radar_lbl_decouple_down"
                intensity = compute_intensity_score(abs_bar, atr, vol, z, rsi, decoupled=True)
                items.append(MarketAnomalyItem(q, snap, "decouple", key, {"chg": f"{bar_chg:+.1f}%"}, intensity))
            elif vol >= max(4.0, eff_vol + 1.0) and abs_bar >= (eff_1h * 0.75):
                intensity = compute_intensity_score(abs_bar, atr, vol, z, rsi)
                items.append(MarketAnomalyItem(q, snap, "volume", "radar_lbl_volume", {"vol": f"{vol:.1f}", "chg": f"{bar_chg:+.1f}%"}, intensity))
            elif rsi is not None and ((rsi <= 20 or rsi >= 82) and abs_bar >= (eff_1h * 0.8) and abs_24h >= min_24h):
                key = "radar_lbl_rsi_low_shock" if rsi <= 20 else "radar_lbl_rsi_high_shock"
                intensity = compute_intensity_score(max(abs_bar, abs_24h * 0.4), atr, vol, z, rsi)
                items.append(MarketAnomalyItem(q, snap, "rsi_extreme", key, {"chg": f"{bar_chg:+.1f}%"}, intensity))
            elif not for_alert and rsi is not None and (rsi <= 26 or rsi >= 76):
                key = "radar_lbl_rsi_low" if rsi <= 26 else "radar_lbl_rsi_high"
                intensity = compute_intensity_score(max(abs_bar, abs_24h * 0.35), atr, vol, z, rsi)
                items.append(MarketAnomalyItem(q, snap, "rsi_extreme", key, {"chg": f"{bar_chg:+.1f}%"}, intensity))

        # 2. BIST leaders (optional/regional)
        if include_bist and (not for_alert or is_market_open("bist")):
            async def _analyze_bist(ticker: str) -> tuple[AssetQuote | None, TechnicalSnapshot | None]:
                q = await self.prices.get_quote(ticker)
                if not q:
                    return None, None
                res = resolve_symbol(ticker)
                if not res:
                    return q, None
                candles = await self.prices.yahoo.get_candles(res, interval="1h", range_="1mo")
                snap = build_technical_snapshot(candles, "1h") if len(candles) >= 16 else None
                return q, snap

            bist_results = await asyncio.gather(*(_analyze_bist(t) for t in BIST_LEADERS))
            for q, snap in bist_results:
                if not q or not snap or snap.last_bar_change_pct is None:
                    continue
                if for_alert and not await self.should_alert_item(q.symbol, q.price, snap.last_candle_ts):
                    continue
                bar_chg = snap.last_bar_change_pct
                abs_bar = abs(bar_chg)
                atr = snap.atr_14_pct or 1.2
                vol = snap.volume_ratio or 1.0
                rsi = snap.rsi_14
                z = snap.return_zscore
                if abs_bar >= max(2.2, atr * 2.0) and vol >= 2.0:
                    key = "radar_lbl_bist_up" if bar_chg > 0 else "radar_lbl_bist_down"
                    intensity = compute_intensity_score(abs_bar, atr, vol, z, rsi)
                    items.append(MarketAnomalyItem(q, snap, "shock", key, {"chg": f"{bar_chg:+.1f}%"}, intensity))
                elif not for_alert and rsi is not None and (rsi <= 26 or rsi >= 76):
                    key = "radar_lbl_bist_low" if rsi <= 26 else "radar_lbl_bist_high"
                    intensity = compute_intensity_score(abs(q.change_pct), atr, vol, z, rsi)
                    items.append(MarketAnomalyItem(q, snap, "rsi_extreme", key, {"chg": f"{q.change_pct:+.1f}%"}, intensity))

        # 3. Dynamic US Most Actives (volume-driven — catches hot IPOs & earnings breakouts)
        if not for_alert or is_market_open("us"):
            us_actives = await self.prices.yahoo.get_us_most_actives(count=20, min_volume=5_000_000, min_price=2.0)

            async def _analyze_us(q: AssetQuote) -> tuple[AssetQuote, TechnicalSnapshot | None]:
                snap = await self.prices.get_technicals(q.symbol, "scalper")
                return q, snap

            us_results = await asyncio.gather(*(_analyze_us(q) for q in us_actives))
            for q, snap in us_results:
                ts = snap.last_candle_ts if snap else 0
                if for_alert and not await self.should_alert_item(q.symbol, q.price, ts):
                    continue
                abs_daily = abs(q.change_pct)
                bar_chg = snap.last_bar_change_pct if snap and snap.last_bar_change_pct is not None else q.change_pct
                abs_bar = abs(bar_chg)
                atr = snap.atr_14_pct if snap and snap.atr_14_pct else 1.5
                vol = snap.volume_ratio if snap and snap.volume_ratio else 1.5
                z = snap.return_zscore if snap else None
                rsi = snap.rsi_14 if snap else None
                if abs_bar >= max(2.5, atr * 2.0) or (not for_alert and abs_daily >= 6.0):
                    key = "radar_lbl_us_up" if q.change_pct >= 0 else "radar_lbl_us_down"
                    detail = f"{q.change_pct:+.1f}%"
                    intensity = compute_intensity_score(max(abs_bar, abs_daily * 0.75), atr, vol, z, rsi)
                    items.append(MarketAnomalyItem(q, snap or build_technical_snapshot([], "1h"), "shock", key, {"detail": detail}, intensity))

        # 4. Commodities (Gold, Silver, Brent, WTI, NatGas, Copper) & FX
        if not for_alert or is_market_open("fx_gold"):
            async def _analyze_fx(ticker: str) -> tuple[AssetQuote | None, TechnicalSnapshot | None]:
                q = await self.prices.get_quote(ticker)
                if not q:
                    return None, None
                snap = await self.prices.get_technicals(q.symbol, "scalper")
                return q, snap

            fx_results = await asyncio.gather(*(_analyze_fx(t) for t in COMMODITY_FX_LEADERS))
            for q, snap in fx_results:
                if not q:
                    continue
                ts = snap.last_candle_ts if snap else 0
                if for_alert and not await self.should_alert_item(q.symbol, q.price, ts):
                    continue
                bar_chg = snap.last_bar_change_pct if snap and snap.last_bar_change_pct is not None else 0.0
                atr = snap.atr_14_pct if snap and snap.atr_14_pct else 0.7
                z = snap.return_zscore if snap else None
                rsi = snap.rsi_14 if snap else None
                abs_bar = abs(bar_chg)
                abs_daily = abs(q.change_pct)
                if abs_bar >= max(1.2, atr * 2.0) or (not for_alert and abs_daily >= 2.5):
                    move = bar_chg if abs_bar >= 1.2 else q.change_pct
                    key = "radar_lbl_comm_up" if move >= 0 else "radar_lbl_comm_down"
                    detail = f"1h {bar_chg:+.1f}%" if abs_bar >= 1.2 else f"{q.change_pct:+.1f}%"
                    intensity = compute_intensity_score(max(abs_bar * 1.5, abs_daily * 1.2), atr, None, z, rsi)
                    items.append(MarketAnomalyItem(q, snap or build_technical_snapshot([], "1h"), "shock", key, {"detail": detail}, intensity))

        # 5. VIX panic spike (only when US market is open during autonomous alerts!)
        if not for_alert or is_market_open("us"):
            vix_q = await self.prices.get_quote("VIX")
            if vix_q and vix_q.change_pct >= 10.0 and (not for_alert or await self.should_alert_item("^VIX", vix_q.price, 0)):
                items.append(
                    MarketAnomalyItem(
                        vix_q, build_technical_snapshot([], "1h"), "macro",
                        "radar_lbl_vix", {"chg": f"+{vix_q.change_pct:.1f}%"}, min(100.0, 60.0 + vix_q.change_pct * 2.0),
                    )
                )

        items.sort(key=lambda x: x.intensity, reverse=True)
        top_items = items[:20]

        # Attach filtered news headlines for top 6 anomalies
        async def _attach_news(item: MarketAnomalyItem) -> None:
            sym = item.quote.symbol
            if sym in NEWS_QUERY_MAP:
                item.headline = await self.prices.yahoo.get_latest_headline(NEWS_QUERY_MAP[sym], ticker_hint="")
            else:
                hint = sym if item.quote.market == "us" else ""
                item.headline = await self.prices.yahoo.get_latest_headline(sym, ticker_hint=hint)

        await asyncio.gather(*(_attach_news(it) for it in top_items[:6]))

        report = MarketRadarReport(
            btc_1h_pct=btc_1h,
            breadth_up=breadth_up,
            breadth_down=breadth_down,
            total_scanned=total,
            regime_shock_key=shock_key,
            regime_shock_params=shock_params,
            items=top_items,
        )
        if not for_alert:
            self._last_report = (time.monotonic(), report)
        return report
