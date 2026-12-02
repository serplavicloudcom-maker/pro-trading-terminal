import os
import asyncio
import logging
from contextlib import asynccontextmanager

import yfinance as yf
import pandas as pd
import numpy as np
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from aiogram import Bot, Dispatcher, types
from aiogram.filters import CommandStart
from aiogram.types import WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
WEBAPP_URL = os.environ.get("RENDER_EXTERNAL_URL", "")

bot = Bot(token=BOT_TOKEN) if BOT_TOKEN else None
dp = Dispatcher()

if bot:
    @dp.message(CommandStart())
    async def cmd_start(message: types.Message):
        url = WEBAPP_URL or os.environ.get("WEBAPP_URL", "https://google.com")
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📊 Відкрити PRO Термінал", web_app=WebAppInfo(url=url))]
        ])
        await message.answer(
            "👋 <b>Вітаю у PRO Signals Terminal!</b>\n\n"
            "Аналізуй 28 валютних пар за допомогою професійних індикаторів у реальному часі.\n\n"
            "👇 Натисни кнопку нижче, щоб запустити додаток:",
            parse_mode="HTML",
            reply_markup=kb
        )

@asynccontextmanager
async def lifespan(app: FastAPI):
    polling_task = None
    if bot:
        await bot.delete_webhook(drop_pending_updates=True)
        polling_task = asyncio.create_task(dp.start_polling(bot))
        logging.info("Telegram bot polling started")
    yield
    if polling_task:
        polling_task.cancel()
        await bot.session.close()

app = FastAPI(lifespan=lifespan)

class SignalRequest(BaseModel):
    pair: str
    minutes: int
    lang: str = "uk"

TEXTS = {
    "uk": {
        "err_data": "Недостатньо ринкових даних для цієї пари. Спробуйте іншу.",
        "rsi_low": "RSI ({val}) у зоні перепроданості — очікується імпульс вгору",
        "rsi_high": "RSI ({val}) у зоні перекупленості — очікується відкат вниз",
        "ema_up": "Ціна вище EMA 9 та EMA 21 — підтверджений висхідний тренд",
        "ema_dn": "Ціна нижче EMA 9 та EMA 21 — підтверджений низхідний тренд",
        "macd_up": "MACD перетнув сигнальну лінію знизу вгору (бичачий сигнал)",
        "macd_dn": "MACD перетнув сигнальну лінію зверху вниз (ведмежий сигнал)",
        "bb_low": "Ціна торкнулася нижньої межі Bollinger Bands (зона підтримки)",
        "bb_high": "Ціна торкнулася верхньої межі Bollinger Bands (зона опору)",
        "stoch_up": "Stochastic розвертається вгору із зони перепроданості",
        "stoch_dn": "Stochastic розвертається вниз із зони перекупленості",
        "flat": "Ринок у фазі консолідації (флет). Рекомендуємо зачекати чіткого імпульсу",
        "vol_low": "Низька",
        "vol_mid": "Оптимальна",
        "vol_high": "Висока"
    },
    "ru": {
        "err_data": "Недостаточно рыночных данных для этой пары. Попробуйте другую.",
        "rsi_low": "RSI ({val}) в зоне перепроданности — ожидается импульс вверх",
        "rsi_high": "RSI ({val}) в зоне перекупленности — ожидается откат вниз",
        "ema_up": "Цена выше EMA 9 и EMA 21 — подтвержденный восходящий тренд",
        "ema_dn": "Цена ниже EMA 9 и EMA 21 — подтвержденный нисходящий тренд",
        "macd_up": "MACD пересек сигнальную линию снизу вверх (бычий сигнал)",
        "macd_dn": "MACD пересек сигнальную линию сверху вниз (медвежий сигнал)",
        "bb_low": "Цена коснулась нижней границы Bollinger Bands (зона поддержки)",
        "bb_high": "Цена коснулась верхней границы Bollinger Bands (зона сопротивления)",
        "stoch_up": "Stochastic разворачивается вверх из зоны перепроданности",
        "stoch_dn": "Stochastic разворачивается вниз из зоны перекупленности",
        "flat": "Рынок в фазе консолидации (флэт). Рекомендуем дождаться четкого импульса",
        "vol_low": "Низкая",
        "vol_mid": "Оптимальная",
        "vol_high": "Высокая"
    },
    "en": {
        "err_data": "Not enough market data for this pair. Please try another one.",
        "rsi_low": "RSI ({val}) is oversold — bullish bounce expected",
        "rsi_high": "RSI ({val}) is overbought — bearish pullback expected",
        "ema_up": "Price above EMA 9 & EMA 21 — confirmed uptrend",
        "ema_dn": "Price below EMA 9 & EMA 21 — confirmed downtrend",
        "macd_up": "MACD crossed above signal line (bullish momentum)",
        "macd_dn": "MACD crossed below signal line (bearish momentum)",
        "bb_low": "Price touched lower Bollinger Band (support zone)",
        "bb_high": "Price touched upper Bollinger Band (resistance zone)",
        "stoch_up": "Stochastic turning up from oversold territory",
        "stoch_dn": "Stochastic turning down from overbought territory",
        "flat": "Market is consolidating (flat). Recommended to wait for a clear breakout",
        "vol_low": "Low",
        "vol_mid": "Optimal",
        "vol_high": "High"
    }
}

def analyze_market(df: pd.DataFrame):
    close = df['Close']
    high = df['High']
    low = df['Low']

    # 1. EMA 9 & 21
    ema9 = close.ewm(span=9, adjust=False).mean()
    ema21 = close.ewm(span=21, adjust=False).mean()

    # 2. RSI (14)
    delta = close.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))

    # 3. MACD (12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    macd_sig = macd.ewm(span=9, adjust=False).mean()

    # 4. Bollinger Bands (20, 2)
    sma20 = close.rolling(window=20).mean()
    std20 = close.rolling(window=20).std()
    bb_upper = sma20 + (std20 * 2)
    bb_lower = sma20 - (std20 * 2)

    # 5. Stochastic (14, 3)
    low14 = low.rolling(window=14).min()
    high14 = high.rolling(window=14).max()
    stoch_k = 100 * ((close - low14) / (high14 - low14).replace(0, np.nan))

    # Волатильність (ширина каналу Боллінджера у %)
    bb_width = ((bb_upper.iloc[-1] - bb_lower.iloc[-1]) / sma20.iloc[-1]) * 100

    return {
        "price": float(close.iloc[-1]),
        "ema9": float(ema9.iloc[-1]),
        "ema21": float(ema21.iloc[-1]),
        "rsi": float(rsi.fillna(50).iloc[-1]),
        "macd": float(macd.iloc[-1]),
        "macd_sig": float(macd_sig.iloc[-1]),
        "bb_upper": float(bb_upper.iloc[-1]),
        "bb_lower": float(bb_lower.iloc[-1]),
        "stoch": float(stoch_k.fillna(50).iloc[-1]),
        "bb_width": float(bb_width)
    }

@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    with open("index.html", "r", encoding="utf-8") as f:
        return f.read()

@app.post("/api/signal")
async def get_signal(req: SignalRequest):
    t = TEXTS.get(req.lang, TEXTS["uk"])
    ticker = req.pair.replace("/", "") + "=X"
    interval = "1m" if req.minutes <= 5 else "5m"

    try:
        df = yf.download(ticker, period="1d", interval=interval, progress=False)
        if df.empty or len(df) < 30:
            return {"error": t["err_data"]}
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        m = analyze_market(df)
        score = 0.0
        reasons = []

        if m["price"] > m["ema9"] > m["ema21"]:
            score += 2.0
            reasons.append(t["ema_up"])
        elif m["price"] < m["ema9"] < m["ema21"]:
            score -= 2.0
            reasons.append(t["ema_dn"])

        if m["rsi"] < 36:
            score += 2.0
            reasons.append(t["rsi_low"].format(val=round(m["rsi"], 1)))
        elif m["rsi"] > 64:
            score -= 2.0
            reasons.append(t["rsi_high"].format(val=round(m["rsi"], 1)))

        if m["macd"] > m["macd_sig"]:
            score += 1.5
            reasons.append(t["macd_up"])
        else:
            score -= 1.5
            reasons.append(t["macd_dn"])

        if m["price"] <= m["bb_lower"] * 1.0002:
            score += 1.5
            reasons.append(t["bb_low"])
        elif m["price"] >= m["bb_upper"] * 0.9998:
            score -= 1.5
            reasons.append(t["bb_high"])

        if m["stoch"] < 25:
            score += 1.0
            reasons.append(t["stoch_up"])
        elif m["stoch"] > 75:
            score -= 1.0
            reasons.append(t["stoch_dn"])

        if m["bb_width"] < 0.08:
            vol_label = t["vol_low"]
        elif m["bb_width"] > 0.35:
            vol_label = t["vol_high"]
        else:
            vol_label = t["vol_mid"]

        bull_power = int(min(95, max(5, 50 + score * 6)))

        if score >= 2.0:
            direction = "BUY"
            win_prob = min(94, int(74 + abs(score) * 2.8))
        elif score <= -2.0:
            direction = "SELL"
            win_prob = min(94, int(74 + abs(score) * 2.8))
        else:
            direction = "PAUSE"
            win_prob = 50
            reasons = [t["flat"]]

        decimals = 3 if "JPY" in req.pair else 5
        return {
            "direction": direction,
            "win_prob": win_prob,
            "entry": round(m["price"], decimals),
            "rsi": round(m["rsi"], 1),
            "volatility": vol_label,
            "bull_power": bull_power,
            "reasons": reasons[:3]
        }
    except Exception as e:
        return {"error": f"Server error: {str(e)}"}

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 10000))
    uvicorn.run(app, host="0.0.0.0", port=port)
    
