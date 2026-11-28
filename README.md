<div align="center">

# 📡 PulseRadar

**Autonomous Multi-Asset Market & Anomaly Radar for Telegram**

*Zero commands to memorize. No watchlist required. Pure investor signal — zero technical jargon.*

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![aiogram 3](https://img.shields.io/badge/aiogram-3.x-26A5E4?style=flat-square&logo=telegram&logoColor=white)](https://docs.aiogram.dev)
[![SQLite WAL](https://img.shields.io/badge/SQLite-WAL-003B57?style=flat-square&logo=sqlite&logoColor=white)](https://sqlite.org)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?style=flat-square&logo=docker&logoColor=white)](https://www.docker.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e?style=flat-square)](LICENSE)

[Features](#-features) • [Preview](#-telegram-experience) • [How Detection Works](#-anomaly-detection-engine) • [Quick Start](#-quick-start) • [Configuration](#%EF%B8%8F-configuration)

</div>

---

## 🎯 Why PulseRadar?

Most market bots either spam you on stale 24-hour percentages or bury you under noisy `RSI / ATR / MACD` jargon. **PulseRadar** is designed like an autonomous analyst in your pocket:

- **No setup friction:** Runs out of the box with no watchlist required — continuously scans global markets and notifies you only when statistically unusual moves happen.
- **Signal over noise:** Detects *fresh* 1-hour price shocks, volume spikes, decoupling moves, and broad market waves — never re-alerting on yesterday's move.
- **Context included:** Pairs anomalies with live macro sentiment (**VIX**, **DXY**, **US 10Y Yield**, **Crypto Fear & Greed**) and a **filtered live news headline** explaining *why* an asset is moving.

---

## ✨ Features

| Capability | What It Does |
|---|---|
| 🛰 **Autonomous Anomaly Radar** | Scans **Crypto (Top 40 liquid pairs)**, **US Stocks (dynamic highest-volume movers, catching hot IPOs & earnings)**, **Commodities (Gold, Silver, Brent, WTI, Natural Gas, Copper)**, **FX**, and **VIX** every 5 minutes. |
| 📊 **Investor Cockpit** | One-tap macro snapshot: Fear Index (VIX), Crypto Sentiment, DXY, US 10Y Yield, key markets, and top live anomalies. |
| 📰 **Live News Context** | Automatically fetches and filters relevant headlines for top anomalies so you see the catalyst immediately. |
| ⚡ **Zero-Command UX** | Persistent 4-button bottom menu, in-place market filter tabs (`All` / `Crypto` / `US` / `Commodities`), 1-tap asset drill-down, and inline alert management. |
| 💬 **Natural Language & Multi-Ticker** | Type `btc`, `nvda`, `gold`, `brent`, `btc eth sol`, `nvda above 150 take profit`, or `sol -5%`. |
| 🌙 **Smart Anti-Spam** | Fresh-bar detection, rolling percentage alert baselines, cooldowns, hysteresis, market-hours awareness, and quiet night mode. |
| 🪶 **Ultra-Lightweight** | Single Docker container with embedded **SQLite (WAL)** — no external database required. Runs effortlessly on ARM64 & AMD64. |

> *Default UI is English; additional languages (including Turkish, with optional Borsa Istanbul coverage) can be switched live in `⚙️ Settings` or via `/lang`.*

---

## 📱 Telegram Experience

<table>
<tr>
<td width="50%" valign="top">

**Interactive Anomaly Radar**
```text
🛰 ANOMALY RADAR  •  All (16:43)
━━━━━━━━━━━━━━━━━━━━
🪙 CRYPTO  (2)
🔴 WLFI  $0.0171  -55.2%  [🔴🔴 Extreme]
   ↳ 🧲 Heavy sell-off, oversold (1h -4.8%)

🇺🇸 US STOCKS  (2)
🟢 SNDK  $85.36  +16.0%  [🟠 Strong]
   ↳ Heavy-volume breakout (+16.0%)
   📰 Sandisk Surges on Strong Demand...
🟢 BBD   $2.80   +15.2%  [🟡 Notable]
   ↳ Heavy-volume breakout (+15.2%)
   📰 Banco Bradesco Is Suddenly Hot...

🛢️ COMMODITIES & FX  (2)
🟢 Silver (oz)  $43.70  +9.1%  [🟡 Notable]
   ↳ Sharp rally (+9.1%)
🟢 Natural Gas  $3.49   +6.8%  [🟡 Notable]
   ↳ Sharp rally (+6.8%)
```
*In-place tabs: `[All]` `[Crypto]` `[US]` `[Commodities]` `[Refresh]` + `[🔍 Asset]` drill-down.*

</td>
<td width="50%" valign="top">

**Investor Cockpit (`📊 Market Pulse`)**
```text
📊 Investor Cockpit  (28.11.2026 16:43)
━━━━━━━━━━━━━━━━━━━━
🧠 Market Sentiment & Macro
• Fear Index (VIX): 23.8 — 🟠 Elevated (-11.2%)
• Crypto Sentiment: 😱 Extreme Fear (10/100)
• US Dollar Index (DXY): 104.01 (+0.33%)
• US 10Y Yield: 4.94% (+1.82%)

🌐 Key Markets
• BTC/USDT: $59,414.71 (🔴 -1.09%)
• Gold (oz): $3,682.40 (🟢 +3.75%)
• Brent Oil: $90.84 (🔴 -3.98%)
• S&P 500: $7,297.49 (🟢 +1.60%)

🛰 Top Anomalies Right Now
• WLFI: $0.0171 (-55.2%) — Heavy sell-off
• Silver: $43.70 (+9.1%) — Sharp rally
```
*1-tap buttons: `[🔄 Refresh]` `[🛰 Anomaly Radar]`.*

</td>
</tr>
</table>

---

## 🧠 Anomaly Detection Engine

Every detected anomaly across Crypto, US Stocks, Commodities, and Macro is ranked on a unified **0–100 Statistical Intensity Score**:

```mermaid
flowchart LR
    A[Market Feeds<br/>Binance + Yahoo + Macro] --> B[Fresh 1h Candle<br/>Return & Volume]
    B --> C{Multi-Factor Scoring}
    C --> D[Return Z-Score<br/>up to 35 pts]
    C --> E[ATR Multiple<br/>up to 30 pts]
    C --> F[Volume Spike Ratio<br/>up to 25 pts]
    C --> G[RSI Extreme & Decoupling<br/>up to 27 pts]
    D & E & F & G --> H[0–100 Intensity Score<br/>Extreme / Strong / Notable]
    H --> I[News Filter + Wave Grouping<br/>& Cooldown]
    I --> J[Telegram Alert]
```

- **Broad Market Wave Grouping:** When ≥55% of top crypto assets move sharply together (or BTC moves ≥2.5% in 1h), PulseRadar sends **one consolidated market-wave alert** instead of flooding your chat.
- **Dynamic US Volume Discovery:** Uses live highest-volume screening rather than a static ticker list — automatically catching newly IPO'd stocks and earnings breakouts.

---

## 🚀 Quick Start

### Docker Compose / Dokploy (Recommended)

```bash
git clone https://github.com/anilsahin-dev/pulse-radar.git
cd pulse-radar
cp .env.example .env
# Add your TELEGRAM_BOT_TOKEN from @BotFather (and optionally ALLOWED_CHAT_IDS)
docker compose up -d --build
```

> **Health Check:** Built-in HTTP endpoint at `http://localhost:8080/health` returns `{"status": "ok", "service": "pulse-radar"}`.

---

## ⚙️ Configuration

| Variable | Default | Description |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | *(required)* | Bot token from [@BotFather](https://t.me/BotFather) |
| `ALLOWED_CHAT_IDS` | *(empty = all)* | Comma-separated Telegram chat IDs for private/owner-only mode |
| `DEFAULT_LANGUAGE` | `en` | Initial interface language (`en`, `tr`) |
| `TZ` | `UTC` | Timezone for scheduled briefings & quiet night mode (e.g. `America/New_York`, `Europe/Istanbul`) |
| `ENABLE_BIST` | `false` | Optional regional Borsa Istanbul (BIST) scanning |
| `CRYPTO_SCAN_SECONDS` | `60` | Crypto alert check interval |
| `TRADITIONAL_SCAN_SECONDS` | `300` | Stocks / Commodities / FX alert check interval |
| `DEFAULT_COOLDOWN_MINUTES` | `30` | Cooldown between repeated alerts |
| `HEALTH_PORT` | `8080` | Built-in HTTP `/health` port |

---

## 🧪 Tests

```bash
python3 -m unittest discover -s tests -v
```

## 📄 License

Released under the [MIT License](LICENSE).
