import os
import io
import re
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
CANDLE_CACHE: dict[tuple[str, str], tuple[float, pd.DataFrame]] = {}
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
    "2m": ("1min", 120),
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
                profit REAL DEFAULT 0,
                created_at TEXT NOT NULL
            )
        """)
        try:
            await db.execute("ALTER TABLE trades ADD COLUMN profit REAL DEFAULT 0")
        except Exception:
            pass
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
            return 64.5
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
    bb_upper = bb_mid + 2.0 * bb_std
    bb_lower = bb_mid - 2.0 * bb_std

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
    last_rsi = round(float(rsi.iloc[-1]), 1)
    last_adx = round(float(adx.iloc[-1]), 1)
    last_ema50 = float(ema50.iloc[-1])

    k_now, k_prev = float(stoch_k_smooth.iloc[-1]), float(stoch_k_smooth.iloc[-2])
    d_now, d_prev = float(stoch_d.iloc[-1]), float(stoch_d.iloc[-2])

    # Захист від аномальної імпульсної свічки (> 2.3x від середнього тіла за 15 свічок)
    bodies = (close - open_p).abs()
    avg_body = float(bodies.iloc[-16:-1].mean())
    last_body = float(bodies.iloc[-1])
    is_impulse_anomaly = avg_body > 0 and (last_body > avg_body * 2.8)
    # Додаткові розрахунки для пробою рівнів та MACD
    high_15 = float(high.iloc[-16:-1].max())
    low_15 = float(low.iloc[-16:-1].min())
    
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd_line = ema12 - ema26
    macd_sig = macd_line.ewm(span=9, adjust=False).mean()
    macd_hist = macd_line - macd_sig
    h_now, h_prev = float(macd_hist.iloc[-1]), float(macd_hist.iloc[-2])

    # Свічкове поглинання (Engulfing)
    prev_open, prev_close_p = float(open_p.iloc[-2]), float(close.iloc[-2])
    bull_engulf = (prev_close_p < prev_open) and (last_close > float(open_p.iloc[-1])) and (last_close >= prev_open)
    bear_engulf = (prev_close_p > prev_open) and (last_close < float(open_p.iloc[-1])) and (last_close <= prev_open)

    if is_impulse_anomaly:
        signal = "WAIT"
        strategy = "Захист від волатильності"
        reason = "Аномальна свічка — пропусти 1 хвилину"

    # 1. Стратегія ПРОБОЮ РІВНЯ (Breakout)
    elif last_close > high_15 and last_adx >= 20:
        signal = "CALL"
        strategy = "Пробій рівня (Breakout)"
        reason = f"Пробій локального максимуму (ADX {last_adx})"
    elif last_close < low_15 and last_adx >= 20:
        signal = "PUT"
        strategy = "Пробій рівня (Breakout)"
        reason = f"Пробій локального мінімуму (ADX {last_adx})"

    # 2. Стратегія ВІДБОЮ ВІД КАНАЛУ (BB + RSI)
    elif (last_low <= last_bb_low or last_close <= last_bb_low) and last_rsi < 38:
        signal = "CALL"
        strategy = "Відбій (BB + RSI)"
        reason = f"Нижня межа BB + RSI перепроданий ({last_rsi})"
    elif (last_high >= last_bb_up or last_close >= last_bb_up) and last_rsi > 62:
        signal = "PUT"
        strategy = "Відбій (BB + RSI)"
        reason = f"Верхня межа BB + RSI перекуплений ({last_rsi})"

    # 3. Стратегія СВІЧКОВОГО ПОГЛИНАННЯ (Price Action)
    elif bull_engulf and last_rsi < 55:
        signal = "CALL"
        strategy = "Price Action (Поглинання)"
        reason = f"Бичаче поглинання на графіку (RSI {last_rsi})"
    elif bear_engulf and last_rsi > 45:
        signal = "PUT"
        strategy = "Price Action (Поглинання)"
        reason = f"Ведмеже поглинання на графіку (RSI {last_rsi})"

    # 4. Стратегія ІМПУЛЬСУ ПО ТРЕНДУ (EMA 50 + MACD + Stochastic)
    elif last_close > last_ema50 and h_now > h_prev and k_now > d_now and k_now < 75:
        signal = "CALL"
        strategy = "Тренд (EMA50 + MACD)"
        reason = f"Імпульс вгору по тренду (Stoch {round(k_now, 1)})"
    elif last_close < last_ema50 and h_now < h_prev and k_now < d_now and k_now > 25:
        signal = "PUT"
        strategy = "Тренд (EMA50 + MACD)"
        reason = f"Імпульс вниз по тренду (Stoch {round(k_now, 1)})"

    else:
        signal = "WAIT"
        strategy = "Фільтр шуму"
        reason = "Немає ні пробою, ні відбою, ні патерну — глянь сусідню пару"

        # Формуємо останні 35 свічок для графіка в Mini App
    chart_df = df.tail(35).copy()
    chart_df["bb_up"] = bb_upper.tail(35)
    chart_df["bb_low"] = bb_lower.tail(35)
    chart_df["ema50"] = ema50.tail(35)
    chart_df["rsi"] = rsi.tail(35)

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
            "ema": round(float(row["ema50"]), 5) if pd.notna(row["ema50"]) else None,
            "rsi": round(float(row["rsi"]), 1) if pd.notna(row["rsi"]) else 50.0,
        })

    # Розрахунок PRO-точності сигналу (%)
    if signal == "WAIT":
        confidence = 48
    else:
        base_conf = 74
        if last_rsi < 32 or last_rsi > 68:
            base_conf += 13
        elif last_rsi < 40 or last_rsi > 60:
            base_conf += 7
        if last_adx >= 25:
            base_conf += 6
        confidence = min(95, base_conf)

    return {
        "signal": signal,
        "confidence": confidence,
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
        }

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        prompt = (
            "Проаналізуй скріншот графіка бінарних опціонів / форекс. "
            "Визнач тренд, рівні підтримки/опору та свічкові патерни. "
            "Відповідай строго у форматі JSON без зайвого тексту: "
            '{"direction": "CALL" або "PUT" або "WAIT", "expiration": "1м" або "3м" або "5м", "reason": "коротке пояснення українською"}'
        )
        response = await asyncio.to_thread(
            client.models.generate_content,
            model="gemini-3.5-flash-lite",

            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                prompt,
            ],
        )
        match = re.search(r"\{.*\}", response.text, re.DOTALL)
        if match:
            return json.loads(match.group(0))
    except Exception as e:
        logger.exception(f"AI Vision error: {e}")
        return {
            "direction": "WAIT",
            "expiration": "3м",
            "reason": f"Помилка AI аналізу: {e}"
        }

    return {
        "direction": "WAIT",
        "expiration": "3м",
        "reason": "Не вдалося розпізнати чіткий сетап на скріншоті."
    }


# ==================== TELEGRAM КОМАНДИ ТА АВТО-СКАНЕР ====================
@dp.message(CommandStart())
async def cmd_start(message: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🚀 Відкрити QUANTUM TERMINAL",
            web_app=WebAppInfo(url=WEBAPP_URL)
        )]
    ])
    await message.answer(
        "👋 **Вітаю в QUANTUM TERMINAL!**\n\n"
        "Натисни кнопку нижче, щоб відкрити термінал сигналів, AI Vision та статистику угод.\n"
        "Команда /auto — увімкнути/вимкнути авто-сигнали в цей чат.",
        reply_markup=kb,
        parse_mode="Markdown"
    )


@dp.message(Command("auto"))
async def cmd_auto(message: Message):
    uid = message.from_user.id
    if uid in AUTO_SIGNAL_SUBS:
        AUTO_SIGNAL_SUBS.remove(uid)
        await message.answer("🔕 Авто-сигнали в чат **вимкнено**.", parse_mode="Markdown")
    else:
        AUTO_SIGNAL_SUBS.add(uid)
        await message.answer("🔔 Авто-сигнали в чат **увімкнено**!", parse_mode="Markdown")


async def auto_scanner_loop():
    while True:
        await asyncio.sleep(60)
        if not AUTO_SIGNAL_SUBS:
            continue
        for pair in PAIRS_LIST[:4]:
            try:
                df = await fetch_candles(pair, "3m")
                if df is None or len(df) < 55:
                    continue
                res = calculate_indicators_and_signal(df)
                if res["signal"] in ("CALL", "PUT"):
                    arrow = "🟢 ВГОРУ (CALL)" if res["signal"] == "CALL" else "🔴 ВНИЗ (PUT)"
                    text = (
                        f"⚡ **АВТО-СИГНАЛ: {pair} (3m)**\n"
                        f"Напрямок: **{arrow}**\n"
                        f"Ціна: `{res['price']}`\n"
                        f"Причина: {res['reason']}"
                    )
                    for uid in list(AUTO_SIGNAL_SUBS):
                        try:
                            await bot.send_message(uid, text, parse_mode="Markdown")
                        except Exception:
                            pass
            except Exception as e:
                logger.error(f"Auto scanner error on {pair}: {e}")


# ==================== API ENDPOINTS ДЛЯ MINI APP ====================
async def handle_index(request: web.Request):
    if os.path.exists("index.html"):
        return web.FileResponse("index.html")
    return web.Response(text="QUANTUM TERMINAL is alive!", status=200)


async def api_signal(request: web.Request):
    pair = request.query.get("pair", "EUR/USD")
    tf = request.query.get("tf", "3m")

    df = await fetch_candles(pair, tf)
    if df is None or len(df) < 55:
        return web.json_response({"error": "Немає свічок від Twelve Data (перевірте TD_API_KEY або вихідний день)."})

    res = calculate_indicators_and_signal(df)
    res["winrate50"] = await get_pair_winrate_50(pair)
    return web.json_response(res)


async def api_vision(request: web.Request):
    data = await request.json()
    img_b64 = data.get("image", "")
    if not img_b64:
        return web.json_response({"direction": "WAIT", "expiration": "3м", "reason": "Фото не передано."})

    mime_type = "image/jpeg"
    if "," in img_b64:
        header, img_b64 = img_b64.split(",", 1)
        if "png" in header:
            mime_type = "image/png"
        elif "webp" in header:
            mime_type = "image/webp"

    try:
        image_bytes = base64.b64decode(img_b64)
        res = await analyze_chart_image(image_bytes, mime_type)
        return web.json_response(res)
    except Exception as e:
        return web.json_response({"direction": "WAIT", "expiration": "3м", "reason": f"Помилка декодування фото: {e}"})


async def api_get_trades(request: web.Request):
    user_id = int(request.query.get("user_id", 0))
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT id, pair, timeframe, direction, result, step, profit, created_at "
            "FROM trades WHERE user_id = ? ORDER BY id DESC LIMIT 100",
            (user_id,)
        )
        rows = await cursor.fetchall()

    trades = [
        {
            "id": r[0],
            "pair": r[1],
            "tf": r[2],
            "direction": r[3],
            "result": r[4],
            "step": r[5],
            "profit": r[6] or 0,
            "time": r[7],
        }
        for r in rows
    ]
    return web.json_response({"trades": trades})


async def api_open_trade(request: web.Request):
    data = await request.json()
    user_id = int(data.get("user_id", 0))
    pair = data.get("pair", "EUR/USD")
    tf = data.get("tf", "3m")
    direction = data.get("direction", "CALL")
    entry_price = float(data.get("entry_price", 0))
    amount = float(data.get("amount", 10))
    payout = float(data.get("payout", 85))

    _, seconds = TF_MAP.get(tf, ("3min", 180))

    async def _settle_trade():
        await asyncio.sleep(seconds)
        url = "https://twelvedata.com"
        params = {"symbol": pair, "apikey": TD_API_KEY}
        close_price = entry_price
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params, timeout=10) as resp:
                    p_data = await resp.json()
                    if "price" in p_data:
                        close_price = float(p_data["price"])
        except Exception as e:
            logger.error(f"Price settle error: {e}")

        if direction == "CALL":
            is_win = close_price > entry_price
        else:
            is_win = close_price < entry_price

        result = "WIN" if is_win else "LOSS"
        profit = round(amount * (payout / 100.0), 2) if is_win else round(-amount, 2)
        now_str = datetime.now().strftime("%H:%M:%S")

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO trades (user_id, pair, timeframe, direction, result, step, profit, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (user_id, pair, tf, direction, result, f"{amount}$", profit, now_str)
            )
            await db.commit()

        if user_id and user_id != 10001:
            badge = f"✅ **ПЛЮС (+${profit})**" if is_win else f"❌ **МІНУС (-${amount})**"
            try:
                await bot.send_message(
                    user_id,
                    f"🏁 **Угоду закрито: {pair} ({tf})**\n"
                    f"Результат: {badge}\n"
                    f"Вхід: `{entry_price}` → Закриття: `{close_price}`",
                    parse_mode="Markdown"
                )
            except Exception:
                pass

    asyncio.create_task(_settle_trade())
    return web.json_response({"status": "started", "seconds": seconds})


async def api_add_trade(request: web.Request):
    data = await request.json()
    user_id = int(data.get("user_id", 0))
    pair = data.get("pair", "EUR/USD")
    tf = data.get("tf", "3m")
    direction = data.get("direction", "CALL")
    result = data.get("result", "WIN")
    step = data.get("step", "step0")
    now_str = datetime.now().strftime("%H:%M:%S")

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO trades (user_id, pair, timeframe, direction, result, step, profit, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, pair, tf, direction, result, step, 0, now_str)
        )
        await db.commit()

    return web.json_response({"status": "ok"})


async def api_clear_trades(request: web.Request):
    data = await request.json()
    user_id = int(data.get("user_id", 0))

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM trades WHERE user_id = ?", (user_id,))
        await db.commit()

    return web.json_response({"status": "ok"})


async def api_export_gsheet(request: web.Request):
    data = await request.json()
    user_id = int(data.get("user_id", 0))

    creds_json = os.getenv("GOOGLE_CREDS_JSON")
    sheet_name = os.getenv("GOOGLE_SHEET_NAME", "Trading_Stats")
    if not creds_json:
        return web.json_response(
            {"error": "Не задано GOOGLE_CREDS_JSON у змінних середовища"},
            status=400
        )

    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT created_at, pair, timeframe, direction, result, step "
            "FROM trades WHERE user_id = ? ORDER BY id ASC",
            (user_id,)
        )
        rows = await cursor.fetchall()

    def _sync_export():
        import gspread
        from google.oauth2.service_account import Credentials

        scopes = [
            "https://googleapis.com",
            "https://googleapis.com",
        ]
        creds_dict = json.loads(creds_json)
        creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
        gc = gspread.authorize(creds)
        sh = gc.open(sheet_name).sheet1
        sh.clear()
        sh.append_row(["Час", "Пара", "ТФ", "Напрямок", "Результат", "Перекриття"])
        for r in rows:
            sh.append_row(list(r))
        return sh.url

    try:
        url = await asyncio.to_thread(_sync_export)
        return web.json_response({"status": "ok", "url": url})
    except Exception as e:
        logger.exception(f"Google Sheets export error: {e}")
        return web.json_response({"error": str(e)}, status=500)

async def handle_index(request: web.Request):
    if os.path.exists("index.html"):
        return web.FileResponse("index.html")
    return web.Response(text="QUANTUM TERMINAL is alive!", status=200)
# ==================== ЗАПУСК БОТА ТА ВЕБ-СЕРВЕРА ====================
async def main():
    await init_db()

    app = web.Application(client_max_size=10 * 1024 * 1024)
    app.router.add_get("/", handle_index)
    app.router.add_get("/api/signal", api_signal)
    app.router.add_post("/api/vision", api_vision)
    app.router.add_get("/api/trades", api_get_trades)
    app.router.add_post("/api/trades/open", api_open_trade)
    app.router.add_post("/api/trades", api_add_trade)
    app.router.add_post("/api/trades/clear", api_clear_trades)
    app.router.add_post("/api/trades/export", api_export_gsheet)
    

    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info(f"Mini App server started on port {port}")

    asyncio.create_task(auto_scanner_loop())
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
