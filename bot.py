import os
import io
import json
import time
import base64
import asyncio
import logging
from datetime import datetime

import aiohttp
import aiosqlite
import numpy as np
import pandas as pd
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message,
    WebAppInfo,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

# Опціонально для AI Vision (Google Gemini)
try:
    from google import genai
    from google.genai import types
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("trading_terminal")

TG_TOKEN = os.getenv("TG_TOKEN", "YOUR_TELEGRAM_BOT_TOKEN")
TD_API_KEY = os.getenv("TD_API_KEY", "YOUR_TWELVEDATA_API_KEY")
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://example.com").rstrip("/")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
PORT = int(os.getenv("PORT", 8080))
DB_PATH = "terminal.db"

bot = Bot(token=TG_TOKEN)
dp = Dispatcher()

# Розумний кеш на 60 секунд: {(symbol, interval): (timestamp, data_dict)}
CANDLE_CACHE: dict[tuple[str, str], tuple[float, dict]] = {}
CACHE_TTL = 60

# Підписники на авто-сигнали в чат
AUTO_SIGNAL_SUBS: set[int] = set()

PAIRS_LIST = [
    "EUR/USD", "GBP/USD", "USD/JPY",
    "AUD/USD", "USD/CAD", "EUR/GBP",
    "EUR/JPY", "GBP/JPY", "BTC/USD"
]

TF_MAP = {
    "1m": ("1min", 60),
    "2m": ("1min", 120),   # Twelve Data не має 2min, беремо 1min і ресемплимо або експірація 120с
    "3m": ("1min", 180),
    "5m": ("5min", 300),
    "10m": ("5min", 600),
    "15m": ("15min", 900),
    "20m": ("15min", 1200),
}


# ==================== БАЗА ДАНИХ (SQLite) ====================
async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                pair TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                direction TEXT NOT NULL,
                result TEXT NOT NULL,
                step TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS bot_signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pair TEXT NOT NULL,
                direction TEXT NOT NULL,
                result TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        await db.commit()


async def get_pair_winrate_50(pair: str) -> float:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT result FROM bot_signals WHERE pair = ? ORDER BY id DESC LIMIT 50",
            (pair,)
        )
        rows = await cursor.fetchall()
        if not rows:
            return 64.5  # Базова стартова оцінка до накопичення 50 сигналів
        wins = sum(1 for r in rows if r[0] == "WIN")
        valid = sum(1 for r in rows if r[0] in ("WIN", "LOSS"))
        return round((wins / valid) * 100, 1) if valid > 0 else 64.5


# ==================== ОТРИМАННЯ СВІЧОК ТА ІНДИКАТОРИ ====================
async def fetch_candles(symbol: str, tf_label: str) -> pd.DataFrame | None:
    td_interval, _ = TF_MAP.get(tf_label, ("5min", 300))
    cache_key = (symbol, td_interval)
    now = time.time()

    if cache_key in CANDLE_CACHE:
        ts, cached_df = CANDLE_CACHE[cache_key]
        if now - ts < CACHE_TTL:
            return cached_df.copy()

    url = "https://api.twelvedata.com/time_series"
    params = {
        "symbol": symbol,
        "interval": td_interval,
        "outputsize": 100,
        "apikey": TD_API_KEY,
        "order": "ASC"
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params, timeout=10) as resp:
                data = await resp.json()

        if "values" not in data:
            logger.error(f"Twelve Data error for {symbol}: {data}")
            return None

        df = pd.DataFrame(data["values"])
        for col in ["open", "high", "low", "close"]:
            df[col] = df[col].astype(float)

        CANDLE_CACHE[cache_key] = (now, df)
        return df.copy()
    except Exception as e:
        logger.exception(f"Fetch error: {e}")
        return None


def calculate_indicators_and_signal(df: pd.DataFrame) -> dict:
    close = df["close"]
    high = df["high"]
    low = df["low"]
    open_p = df["open"]

    # 1. Bollinger Bands (20, 2.5)
    bb_mid = close.rolling(20).mean()
    bb_std = close.rolling(20).std()
    bb_upper = bb_mid + 2.5 * bb_std
    bb_lower = bb_mid - 2.5 * bb_std

    # 2. RSI (7)
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 7, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 7, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))

    # 3. EMA 50
    ema50 = close.ewm(span=50, adjust=False).mean()

    # 4. Stochastic (14, 3, 3)
    low14 = low.rolling(14).min()
    high14 = high.rolling(14).max()
    stoch_k = 100 * ((close - low14) / (high14 - low14).replace(0, np.nan))
    stoch_k_smooth = stoch_k.rolling(3).mean()
    stoch_d = stoch_k_smooth.rolling(3).mean()

    # 5. ADX (14)
    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs()
    ], axis=1).max(axis=1)

    up_move = high - high.shift(1)
    down_move = low.shift(1) - low
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)

    atr14 = tr.ewm(alpha=1 / 14, adjust=False).mean()
    plus_di = 100 * (pd.Series(plus_dm, index=df.index).ewm(alpha=1 / 14, adjust=False).mean() / atr14)
    minus_di = 100 * (pd.Series(minus_dm, index=df.index).ewm(alpha=1 / 14, adjust=False).mean() / atr14)
    dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan))
    adx = dx.ewm(alpha=1 / 14, adjust=False).mean()

    # Останні значення
    last_close = float(close.iloc[-1])
    last_low = float(low.iloc[-1])
    last_high = float(high.iloc[-1])
    last_bb_up = float(bb_upper.iloc[-1])
    last_bb_low = float(bb_lower.iloc[-1])
    last_bb_mid = float(bb_mid.iloc[-1])
    last_rsi = round(float(rsi.iloc[-1]), 1)
    last_adx = round(float(adx.iloc[-1]), 1)
    last_ema50 = float(ema50.iloc[-1])

    k_now, k_prev = float(stoch_k_smooth.iloc[-1]), float(stoch_k_smooth.iloc[-2])
    d_now, d_prev = float(stoch_d.iloc[-1]), float(stoch_d.iloc[-2])

    # Захист від аномальної імпульсної свічки (> 2.3x від середнього тіла за 15 свічок)
    bodies = (close - open_p).abs()
    avg_body = float(bodies.iloc[-16:-1].mean())
    last_body = float(bodies.iloc[-1])
    is_impulse_anomaly = avg_body > 0 and (last_body > avg_body * 2.3)

    signal = "WAIT"      # CALL | PUT | WAIT
    strategy = "Захист від волатильності"
    reason = "Очікування підтвердження індикаторів"

    if is_impulse_anomaly:
        signal = "WAIT"
        reason = "Виявлено аномальну імпульсну свічку — вхід заблоковано"
    elif last_adx < 25:
        # РЕЖИМ ФЛЕТУ: Bollinger Bands (2.5) + RSI (7)
        strategy = "Флет (BB 2.5 + RSI 7)"
        if (last_low <= last_bb_low or last_close <= last_bb_low) and last_rsi < 30:
            signal = "CALL"
            reason = f"Відбій від нижньої BB + RSI перепроданий ({last_rsi})"
        elif (last_high >= last_bb_up or last_close >= last_bb_up) and last_rsi > 70:
            signal = "PUT"
            reason = f"Відбій від верхньої BB + RSI перекуплений ({last_rsi})"
        else:
            signal = "WAIT"
            reason = "Флет: ціна в межах каналу, чекаємо межі BB + RSI"
    else:
        # РЕЖИМ СИЛЬНОГО ТРЕНДУ: EMA 50 + Stochastic
        strategy = "Тренд (EMA 50 + Stochastic)"
        bull_cross = (k_prev <= d_prev) and (k_now > d_now) and (k_now < 20)
        bear_cross = (k_prev >= d_prev) and (k_now < d_now) and (k_now > 80)

        if last_close > last_ema50 and bull_cross:
            signal = "CALL"
            reason = f"Тренд вгору (> EMA50) + перетин Stochastic < 20"
        elif last_close < last_ema50 and bear_cross:
            signal = "PUT"
            reason = f"Тренд вниз (< EMA50) + перетин Stochastic > 80"
        else:
            signal = "WAIT"
            reason = "Сильний тренд: чекаємо відкат та перетин Stochastic"

    # Формуємо останні 35 свічок для графіка в Mini App
    chart_df = df.tail(35).copy()
    chart_df["bb_up"] = bb_upper.tail(35)
    chart_df["bb_low"] = bb_lower.tail(35)
    chart_df["bb_mid"] = bb_mid.tail(35)

    candles_out = []
    for _, row in chart_df.iterrows():
        candles_out.append({
            "t": row["datetime"][-5:],
            "o": round(float(row["open"]), 5),
            "h": round(float(row["high"]), 5),
            "l": round(float(row["low"]), 5),
            "c": round(float(row["close"]), 5),
            "bu": round(float(row["bb_up"]), 5) if pd.notna(row["bb_up"]) else None,
            "bl": round(float(row["bb_low"]), 5) if pd.notna(row["bb_low"]) else None,
        })

    return {
        "signal": signal,
        "price": round(last_close, 5),
        "rsi": last_rsi,
        "adx": last_adx,
        "ema50": round(last_ema50, 5),
        "bb_upper": round(last_bb_up, 5),
        "bb_lower": round(last_bb_low, 5),
        "strategy": strategy,
        "reason": reason,
        "candles": candles_out,
    }


# ==================== AI VISION (АНАЛІЗ СКРІНШОТІВ) ====================
async def analyze_chart_image(image_bytes: bytes, mime_type: str = "image/jpeg") -> dict:
    if not HAS_GENAI or not GEMINI_API_KEY:
        return {
            "direction": "WAIT",
            "expiration": "3м",
            "reason": "AI Vision не налаштовано (додайте GEMINI_API_KEY у змінні сервера)."
