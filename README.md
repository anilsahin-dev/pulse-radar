<div align="center">

# PulseRadar

**Calm, Autonomous Multi-Asset Market & Anomaly Radar for Telegram**

*Zen typography. Zero clutter. No watchlist required. Signal over noise.*

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![aiogram 3](https://img.shields.io/badge/aiogram-3.x-26A5E4?style=flat-square&logo=telegram&logoColor=white)](https://docs.aiogram.dev)
[![SQLite WAL](https://img.shields.io/badge/SQLite-WAL-003B57?style=flat-square&logo=sqlite&logoColor=white)](https://sqlite.org)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?style=flat-square&logo=docker&logoColor=white)](https://www.docker.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e?style=flat-square)](LICENSE)

[Philosophy](#-philosophy) • [Preview](#-telegram-experience) • [How It Works](#-self-calibrating-impact-engine) • [Quick Start](#-quick-start) • [Configuration](#%EF%B8%8F-configuration)

</div>

---

## Philosophy

Most market bots either spam you on trivial bounces or drown you in emoji soup, button walls, and `RSI / ATR / MACD` jargon. **PulseRadar** is built around **Zen Architecture**:

- **Respects your attention:** Scans every 15 minutes with a minimum 30-minute calm pacing window, 6-hour persistent SQLite deduplication, and quiet night hours — interrupting only when a move truly matters.
- **No setup friction:** Works out of the box with no watchlist required. Continuously monitors global markets across Crypto, US Stocks, Commodities, FX, and Macro.
- **Pure typographic clarity:** Zero inline button clutter on signals or quotes. Every alert reads in under one second with clear price, move, reason, and a filtered news headline when available.

---

## Features

| Capability | What It Does |
|---|---|
| **Self-Calibrating Anomaly Radar** | Learns each asset's own 7-day (`168h`) volatility & volume distribution — zero hardcoded coin tiers. Covers **Crypto (Top 35 liquid pairs)**, **US Stocks (dynamic highest-volume movers, catching hot IPOs & earnings)**, **Commodities (Gold, Silver, Brent, WTI, Natural Gas, Copper)**, **FX**, and **VIX**. |
| **Smart Market Pulse** | One-tap macro snapshot (VIX, DXY, US 10Y, Crypto Sentiment, key markets, notable movers). Scheduled digests stay silent on calm days and send only when movement is noteworthy. |
| **Live News Context** | Filters and attaches a single relevant headline so you immediately see the catalyst behind a breakout. |
| **Natural Language & Multi-Ticker** | Type `btc`, `nvda`, `gold`, `brent`, `btc eth sol`, `nvda above 150 take profit`, or `sol -5%` in DM or groups. |
| **Group-Friendly** | Responds cleanly to owner queries in Telegram groups while keeping groups quiet by default (no unsolicited radar pushes unless enabled). |
| **Ultra-Lightweight** | Single Docker container with embedded **SQLite (WAL)** — zero external database, ARM64 & AMD64 ready. |

> *Default UI is English; additional languages (including Turkish, with optional Borsa Istanbul coverage) can be switched live in `/settings` or `/lang`.*

---

## Telegram Experience

<table>
<tr>
<td width="50%" valign="top">

**Autonomous Signal (Zero Buttons)**
```text
CBRS  $125.23  ▲ +25.8%
1h +8.4% · high-volume breakout

Cerebras Soars 18% on Nvidia Inference Deal:
CTO Says Each Model Generation "Changes the
Shape of Inference"
```

**Multi-Ticker (`btc eth sol`)**
```text
BTC  $59,428.48  ▼ -0.74%
ETH  $2,641.10   ▲ +1.42%
SOL  $184.20     ▲ +2.15%
```

</td>
<td width="50%" valign="top">

**Market Pulse (`/pulse`)**
```text
Market Pulse  01.12.2026 16:20

VIX 23.8 (Elevated) · DXY 104.01 · US10Y 4.94%
Crypto Sentiment · Extreme Fear (10/100)

BTC        $59,414.71  ▼ -1.1%
Gold       $3,682.40   ▲ +3.8%
Brent Oil  $90.84      ▼ -4.0%
EUR/USD    $1.0542     ▲ +0.2%
S&P 500    $7,297.49   ▲ +1.6%
NASDAQ     $21,410.20  ▲ +1.9%
```

</td>
</tr>
</table>

---

## Self-Calibrating Impact Engine

Every asset teaches PulseRadar its own natural behavior using its rolling **7-day (`168h`) candle history**:

```mermaid
flowchart LR
    A[Market Feeds<br/>Binance + Yahoo + Macro] --> B[168h Rolling History<br/>Own P98 & Volume]
    B --> C{Impact Gates}
    C --> D[Exceeds Own 7d P98<br/>or 4h Cumulative Shock]
    C --> E[Body Conviction ≥ 50%<br/>Rejects Fakeout Wicks]
    C --> F[Volume ≥ P93 &<br/>7d Structural Breakout]
    D & E & F --> G[Persistent SQLite Dedup<br/>6h Cooldown & ±4% Delta]
    G --> H[Calm 30m Pacing +<br/>Filtered News Headline]
    H --> I[Zen Telegram Signal]
```

- **Eliminates low-volatility traps:** Uses 7 full days (weekdays + weekends) instead of short windows, so quiet weekend bounces never trigger false alarms.
- **Catches sustained rallies:** Detects both sudden 1-hour breakouts (`≥ 1.15 × P98`) and steady 4-hour cumulative momentum (`≥ 2.25 × P98`).
- **Dynamic US discovery:** Scans live highest-volume US equities rather than a static list — automatically catching newly IPO'd stocks and earnings surges.

---

## Quick Start

### Docker Compose / Dokploy

```bash
git clone https://github.com/panda0x-dev/pulse-radar.git
cd pulse-radar
cp .env.example .env
# Set TELEGRAM_BOT_TOKEN (from @BotFather) and optionally ALLOWED_CHAT_IDS
docker compose up -d --build
```

> Built-in health check at `http://localhost:8080/health` returns `{"status": "ok", "service": "pulse-radar"}`.

---

## Configuration

| Variable | Default | Description |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | *(required)* | Bot token from [@BotFather](https://t.me/BotFather) |
| `ALLOWED_CHAT_IDS` | *(empty = all)* | Comma-separated Telegram user/chat IDs for private access (also allows owner commands in groups) |
| `DEFAULT_LANGUAGE` | `en` | Initial interface language (`en`, `tr`) |
| `TZ` | `UTC` | Timezone for scheduled pulse & quiet night hours |
| `ENABLE_BIST` | `false` | Optional regional Borsa Istanbul (BIST) coverage |
| `CRYPTO_SCAN_SECONDS` | `60` | Crypto alert check interval |
| `TRADITIONAL_SCAN_SECONDS` | `300` | Stocks / Commodities / FX alert check interval |
| `DEFAULT_COOLDOWN_MINUTES` | `30` | Cooldown between repeated alerts |
| `HEALTH_PORT` | `8080` | Built-in HTTP `/health` port |

---

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

Released under the [MIT License](LICENSE).
