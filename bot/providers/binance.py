from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from bot.providers.models import AssetQuote, Candle
from bot.symbols import ResolvedSymbol

logger = logging.getLogger(__name__)

BINANCE_BASES = (
    "https://api.binance.com",
    "https://data-api.binance.vision",
)


class BinanceProvider:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def _get_json(self, path: str, params: dict[str, str | int]) -> dict | list | None:
        for base in BINANCE_BASES:
            try:
                resp = await self._client.get(f"{base}{path}", params=params, timeout=8.0)
                if resp.status_code == 200:
                    return resp.json()
                if resp.status_code == 400:
                    return None  # Invalid symbol
            except httpx.HTTPError as exc:
                logger.debug("Binance %s failed for %s: %s", base, params, exc)
        return None

    async def get_quote(self, resolved: ResolvedSymbol) -> AssetQuote | None:
        data = await self._get_json("/api/v3/ticker/24hr", {"symbol": resolved.provider_symbol})
        if not isinstance(data, dict) or "lastPrice" not in data:
            return None
        try:
            price = float(data["lastPrice"])
            if price <= 0:
                return None
            return AssetQuote(
                symbol=resolved.canonical,
                display=resolved.display,
                market="crypto",
                price=price,
                change_pct=float(data.get("priceChangePercent", 0.0)),
                high_24h=float(data["highPrice"]) if data.get("highPrice") else None,
                low_24h=float(data["lowPrice"]) if data.get("lowPrice") else None,
                volume_24h=float(data["quoteVolume"]) if data.get("quoteVolume") else None,
                currency="USD",
                source="binance",
                fetched_at=datetime.now(timezone.utc),
            )
        except (ValueError, TypeError):
            return None

    async def get_top_usdt_tickers(
        self, min_quote_volume_usd: float = 30_000_000.0, limit: int = 25
    ) -> list[AssetQuote]:
        """Fetch all 24hr tickers in one request and return top liquid non-stable USDT pairs."""
        data = await self._get_json("/api/v3/ticker/24hr", {})
        if not isinstance(data, list):
            return []
        stables = {
            "USDCUSDT", "FDUSDUSDT", "TUSDUSDT", "USDPUSDT", "DAIUSDT",
            "BUSDUSDT", "EURUSDT", "USDEUSDT", "USD1USDT", "XUSDUSDT", "RLUSDUSDT",
        }
        now = datetime.now(timezone.utc)
        quotes: list[AssetQuote] = []
        for row in data:
            try:
                sym = str(row.get("symbol", ""))
                if not sym.endswith("USDT") or sym in stables:
                    continue
                qvol = float(row.get("quoteVolume", 0.0))
                price = float(row.get("lastPrice", 0.0))
                if qvol < min_quote_volume_usd or price <= 0:
                    continue
                base = sym[:-4]
                quotes.append(
                    AssetQuote(
                        symbol=sym,
                        display=f"{base}/USDT",
                        market="crypto",
                        price=price,
                        change_pct=round(float(row.get("priceChangePercent", 0.0)), 2),
                        high_24h=float(row["highPrice"]) if row.get("highPrice") else None,
                        low_24h=float(row["lowPrice"]) if row.get("lowPrice") else None,
                        volume_24h=qvol,
                        currency="USD",
                        source="binance",
                        fetched_at=now,
                    )
                )
            except (ValueError, TypeError):
                continue
        quotes.sort(key=lambda q: q.volume_24h or 0.0, reverse=True)
        return quotes[:limit]

    async def get_candles(
        self, resolved: ResolvedSymbol, interval: str = "1h", limit: int = 40
    ) -> list[Candle]:
        data = await self._get_json(
            "/api/v3/klines",
            {"symbol": resolved.provider_symbol, "interval": interval, "limit": limit},
        )
        if not isinstance(data, list):
            return []
        candles: list[Candle] = []
        for row in data:
            try:
                candles.append(
                    Candle(
                        timestamp=int(row[0]) // 1000,
                        open=float(row[1]),
                        high=float(row[2]),
                        low=float(row[3]),
                        close=float(row[4]),
                        volume=float(row[5]),
                    )
                )
            except (IndexError, ValueError, TypeError):
                continue
        return candles
