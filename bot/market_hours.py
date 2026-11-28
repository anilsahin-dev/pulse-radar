from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

TZ_IST = ZoneInfo("Europe/Istanbul")
TZ_NY = ZoneInfo("America/New_York")


def is_market_open(market: str, now: datetime | None = None) -> bool:
    """Return True if the given market is currently open for live trading."""
    if market == "crypto":
        return True

    dt = now or datetime.now(TZ_IST)

    if market == "bist":
        ist = dt.astimezone(TZ_IST)
        if ist.weekday() >= 5:  # Sat/Sun
            return False
        return time(9, 55) <= ist.time() <= time(18, 15)

    if market == "us":
        ny = dt.astimezone(TZ_NY)
        if ny.weekday() >= 5:
            return False
        # Include pre-market & after-hours window (08:00 - 18:00 ET) for smarter alerts
        return time(8, 0) <= ny.time() <= time(18, 0)

    if market == "fx_gold":
        ny = dt.astimezone(TZ_NY)
        wd = ny.weekday()
        # FX/Gold closed from Fri 17:05 ET to Sun 18:00 ET
        if wd == 5:
            return False
        if wd == 4 and ny.time() > time(17, 5):
            return False
        if wd == 6 and ny.time() < time(18, 0):
            return False
        return True

    return True
