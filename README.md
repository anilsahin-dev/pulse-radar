# 🐼 Panda Radar — Autonomous Multi-Asset Telegram Market & Anomaly Bot

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://python.org)
[![aiogram 3](https://img.shields.io/badge/aiogram-3.x-26A5E4?logo=telegram&logoColor=white)](https://docs.aiogram.dev)
[![Docker Ready](https://img.shields.io/badge/Docker-Ready-2496ED?logo=docker&logoColor=white)](https://www.docker.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**Zero commands to memorize. No watchlist required. Pure investor signal — zero technical jargon.**

Panda Radar is a lightweight, self-hosted Telegram assistant that autonomously monitors **Crypto (Top 40 liquid pairs)**, **US Stocks (dynamic highest-volume movers including hot IPOs)**, **Commodities (Gold, Silver, Brent, WTI, Natural Gas, Copper)**, **FX**, **Macro Risk Barometers (VIX, DXY, US 10Y, Crypto Fear & Greed)**, and **BIST** — alerting you in plain human language only when statistically meaningful anomalies occur.

> 🌐 **Bilingual (English & Turkish):** Switch between 🇬🇧 English and 🇹🇷 Turkish live inside `⚙️ Settings` or via `/lang`.

---

## ✨ Why Panda Radar?

Most price bots either spam you on stale 24h percentages or bury you under noisy `RSI / ATR / MACD` jargon. Panda Radar is built around three investor principles:

1. **Autonomous Anomaly Detection (No Watchlist Needed):**
   - Continuously scans liquid markets every 5 minutes and ranks anomalies on a unified **0–100 Statistical Intensity Score** (`🔴🔴 Extreme`, `🟠 Strong`, `🟡 Notable`) combining:
     - **Fresh-bar Return Z-Score** (statistical rarity of the *latest* candle, never re-triggering on stale 24h moves)
     - **ATR Volatility Multiple** (normalized to each asset's own normal range)
     - **Volume Spike Ratio** (20-bar volume confirmation)
     - **Decoupling Detection** (catching assets breaking out independently while BTC is calm)
     - **Broad Market Wave Grouping** (1 unified summary instead of 15 spam alerts during market-wide sell-offs)
   - Automatically attaches a **relevant live news headline** when available so you immediately see *why* it's moving.

2. **Investor Cockpit (`📊 Market Pulse`):**
   - One tap gives you **Market Sentiment** (VIX, Crypto Fear & Greed, DXY, US 10Y Yield), **Key Markets**, and the **Top 3 Live Anomalies**.

3. **Zero-Friction UX & Natural Language:**
   - Persistent 4-button bottom menu (`🛰 Anomaly Radar`, `📊 Market Pulse`, `🔔 My Alerts`, `⚙️ Settings`) + interactive in-place market filter tabs (`All` / `Crypto` / `US` / `Commodities` / `BIST`).
   - Just type:
     - `btc`, `nvda`, `gold`, `brent`, `vix` → instant quote with visual day-range bar & 1-tap `+5%/-5%` alerts
     - `btc eth sol` or `nvda, aapl, tsla` → compact multi-ticker snapshot
     - `btc above 95000 take profit` or `thyao 280 altı alım yeri` → target alert with your strategy note attached!
     - `sol -5%` → rolling percentage alert (auto-updates base price so it never spams on flat prices)

---

## 📱 Preview

```text
🛰 ANOMALY RADAR  •  All (19:35)
━━━━━━━━━━━━━━━━━━━━
🪙 CRYPTO  (2)
🔴 WLFI  $0.0168  -56.0%  [🔴🔴 Extreme]
   ↳ 🧲 Heavy sell-off, deep oversold zone (1h -5.1%)

🇺🇸 US STOCKS  (2)
🟢 SNDK  $85.36  +16.0%  [🔴🔴 Extreme]
   ↳ Heavy-volume breakout (+16.0%)
   📰 Sandisk Is Still Up 188% in 2026...

🛢️ COMMODITIES & FX  (2)
🟢 Silver (oz)  $43.702  +9.1%  [🟠 Strong]
   ↳ Sharp rally (+9.1%)
```

---

## 🚀 Quick Start (Docker Compose / Dokploy)

1. **Clone the repository**
   ```bash
   git clone https://github.com/<your-username>/panda-price-bot.git
   cd panda-price-bot
   ```

2. **Configure environment**
   ```bash
   cp .env.example .env
   # Edit .env and set TELEGRAM_BOT_TOKEN (from @BotFather) and ALLOWED_CHAT_IDS
   ```

3. **Run**
   ```bash
   docker compose up -d --build
   ```

No external database required — uses embedded **SQLite (WAL mode)** on a persistent Docker volume (`~120–170 MB RAM`, ARM64 & AMD64 compatible).

---

## ⚙️ Environment Variables

| Variable | Default | Description |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | *(required)* | Bot token from [@BotFather](https://t.me/BotFather) |
| `ALLOWED_CHAT_IDS` | *(empty = all)* | Comma-separated Telegram chat IDs for owner-only access |
| `DEFAULT_LANGUAGE` | `en` | Default UI language (`en` or `tr`) |
| `TZ` | `UTC` | Timezone for scheduled daily briefings & quiet hours (e.g. `Europe/Istanbul`, `America/New_York`) |
| `ENABLE_BIST` | `true` | Include BIST (Borsa Istanbul) in Turkish mode |
| `CRYPTO_SCAN_SECONDS` | `60` | Crypto alert scan interval |
| `TRADITIONAL_SCAN_SECONDS` | `300` | Stocks/Commodities/FX alert scan interval |
| `DEFAULT_COOLDOWN_MINUTES` | `30` | Cooldown between repeated alerts |
| `HEALTH_PORT` | `8080` | Built-in HTTP `/health` endpoint port |

---

## 🧪 Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## 📄 License

MIT License — see [LICENSE](LICENSE).
