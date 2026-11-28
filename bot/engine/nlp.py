from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class QuoteIntent:
    raw_symbols: list[str]


@dataclass(frozen=True)
class AlertIntent:
    raw_symbol: str
    condition: str  # "above", "below", "pct_up", "pct_down", "pct_any", "auto"
    target_value: float
    note: str = ""


@dataclass(frozen=True)
class GreetingIntent:
    pass


ParsedIntent = QuoteIntent | AlertIntent | GreetingIntent | None

GREETING_WORDS = {
    "selam", "slm", "merhaba", "mrb", "sa", "hi", "hello", "hey", "naber",
    "günaydın", "gunaydin", "yardım", "yardim", "help", "komutlar", "menü", "menu",
}

CHAT_STOP_WORDS = {
    "tamam", "ok", "okay", "eyvallah", "eyw", "teşekkür", "tesekkur", "teşekkürler",
    "tesekkurler", "sağol", "sagol", "evet", "hayır", "hayir", "yok", "olur",
    "süper", "super", "harika", "güzel", "guzel", "anladım", "anladim", "peki",
    "hmm", "hmmm", "iyi", "kötü", "kotu", "thanks", "thx", "lol", "haha",
}

QUERY_NOISE_WORDS = {
    "fiyat", "fiyatı", "fiyati", "kaç", "kac", "tl", "usd", "nedir", "ne", "kadar",
    "price", "durum", "analiz", "teknik", "bugün", "bugun",
}

ALERT_STOP_WORDS = {
    "üstü", "ustu", "üstüne", "ustune", "yukarı", "yukari", "yüksel", "yuksel",
    "yükselirse", "yukselirse", "artar", "artarsa", "çık", "cik", "çıkarsa", "cikarsa",
    "geç", "gec", "geçerse", "gecerse", "above", "over", "up",
    "altı", "alti", "altına", "altina", "aşağı", "asagi", "düş", "dus", "düşerse", "duserse",
    "iner", "inerse", "azalı", "azali", "below", "under", "down",
    "haber", "ver", "uyar", "alarm", "kur", "olursa", "olunca", "yüzde", "yuzde", "oynarsa",
}

UP_WORDS = (
    "üstü", "ustu", "üstüne", "ustune", "yukarı", "yukari", "yüksel", "yuksel",
    "artar", "çık", "cik", "geç", "gec", "above", "over", "up", ">", "+",
)
DOWN_WORDS = (
    "altı", "alti", "altına", "altina", "aşağı", "asagi", "düş", "dus",
    "iner", "inerse", "azalı", "azali", "below", "under", "down", "<", "-",
)

_NUM_RE = re.compile(r"([+-]?\s*%?\s*\d+(?:[.,]\d+)?\s*%?)")


def _parse_number(token: str) -> tuple[float | None, bool, str | None]:
    s = token.strip()
    is_pct = "%" in s
    sign: str | None = None
    if s.startswith("+"):
        sign = "+"
    elif s.startswith("-"):
        sign = "-"
    cleaned = s.replace("%", "").replace("+", "").replace("-", "").strip()
    if "." in cleaned and "," in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    elif cleaned.count(".") == 1:
        left, right = cleaned.split(".")
        if len(right) == 3 and len(left) >= 1 and left != "0":
            cleaned = left + right
    try:
        val = float(cleaned)
        return (val if val > 0 else None), is_pct, sign
    except ValueError:
        return None, is_pct, sign


def _looks_like_symbol(tok: str) -> bool:
    low = tok.lower()
    if low in GREETING_WORDS or low in CHAT_STOP_WORDS or low in QUERY_NOISE_WORDS:
        return False
    return 2 <= len(tok) <= 12 and all(ch.isalnum() or ch in ".-^=$/çğıöşüÇĞİÖŞÜ" for ch in tok)


def parse_user_text(text: str) -> ParsedIntent:
    """Parse free-text Turkish/English single/multi quotes and alert commands with optional notes."""
    raw = text.strip()
    if not raw or raw.startswith("/"):
        return None

    # Normalize multi-word Turkish aliases at start
    for phrase, replacement in (
        ("gram altın", "GRAM"),
        ("gram altin", "GRAM"),
        ("çeyrek altın", "CEYREK"),
        ("ceyrek altin", "CEYREK"),
        ("ons altın", "ONS"),
        ("ons altin", "ONS"),
    ):
        if raw.lower().startswith(phrase):
            raw = replacement + raw[len(phrase):]
            break

    tokens = raw.split()
    if not tokens:
        return None

    # Single token
    if len(tokens) == 1:
        tok = tokens[0]
        low = tok.lower()
        if low in GREETING_WORDS:
            return GreetingIntent()
        if low in CHAT_STOP_WORDS:
            return None
        if _looks_like_symbol(tok):
            return QuoteIntent(raw_symbols=[tok])
        return None

    symbol_tok = tokens[0]
    if symbol_tok.lower() in CHAT_STOP_WORDS or symbol_tok.lower() in GREETING_WORDS:
        return GreetingIntent() if symbol_tok.lower() in GREETING_WORDS else None

    rest = " ".join(tokens[1:])
    rest_lower = rest.lower()

    # Check if there is a number -> AlertIntent (with optional strategy note!)
    match = _NUM_RE.search(rest)
    if match:
        val, is_pct, sign = _parse_number(match.group(1))
        if val is None:
            return None

        has_up = sign == "+" or any(w in rest_lower for w in UP_WORDS if w != "+")
        has_down = sign == "-" or any(w in rest_lower for w in DOWN_WORDS if w != "-")

        if is_pct or "yüzde" in rest_lower or "yuzde" in rest_lower:
            cond = "pct_up" if (has_up and not has_down) else ("pct_down" if (has_down and not has_up) else "pct_any")
        else:
            cond = "above" if (has_up and not has_down) else ("below" if (has_down and not has_up) else "auto")

        # Extract optional note from remaining non-keyword words after removing the number
        after_num = (rest[: match.start()] + " " + rest[match.end() :]).strip()
        note_words = [
            w for w in after_num.split()
            if w.lower().strip(".,!?<>+-") not in ALERT_STOP_WORDS and w not in (">", "<", "+", "-")
        ]
        note = " ".join(note_words).strip()
        return AlertIntent(raw_symbol=symbol_tok, condition=cond, target_value=val, note=note)

    # No number: check if natural question ("dolar kaç tl", "gram ne kadar")
    rest_words = [w.lower().strip("?.,!") for w in tokens[1:]]
    if any(w in QUERY_NOISE_WORDS for w in rest_words) and _looks_like_symbol(symbol_tok):
        return QuoteIntent(raw_symbols=[symbol_tok])

    # Multi-symbol query (e.g. "btc eth sol" or "btc, eth, sol", up to 8 symbols)
    comma_tokens = [t.strip() for t in re.split(r"[\s,]+", raw) if t.strip()]
    if 2 <= len(comma_tokens) <= 8 and all(_looks_like_symbol(t) for t in comma_tokens):
        return QuoteIntent(raw_symbols=comma_tokens)

    return None
