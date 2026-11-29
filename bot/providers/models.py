from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class Candle:
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True)
class AssetQuote:
    symbol: str          # canonical e.g. "BTCUSDT", "THYAO.IS", "GRAM"
    display: str         # friendly e.g. "BTC/USDT", "THYAO", "Gram Altın"
    market: str          # "crypto", "bist", "us", "fx_gold"
    price: float
    change_pct: float    # 24h / daily change %
    high_24h: float | None
    low_24h: float | None
    volume_24h: float | None
    currency: str        # "USD", "TRY"
    source: str          # "binance", "yahoo", "synthetic"
    fetched_at: datetime = datetime.now(timezone.utc)


@dataclass(frozen=True)
class TechnicalSnapshot:
    rsi_14: float | None
    atr_14_pct: float | None
    volume_ratio: float | None  # latest volume / 20-bar avg
    last_bar_change_pct: float | None  # fresh latest candle move %
    return_zscore: float | None  # statistical Z-Score of latest bar return
    support: float | None
    resistance: float | None
    trend_code: str             # "strong_up", "up", "flat", "down", "strong_down"
    interval: str               # "1h", "4h", "1d"
    last_candle_ts: int = 0
    # Self-calibrating 7-day impact metrics
    p98_return_pct: float | None = None
    move_4h_pct: float | None = None
    body_ratio: float | None = None
    vol_percentile: float | None = None
    range_pos_7d: float | None = None
