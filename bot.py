import os
import io
import json
import asyncio
import logging
from pathlib import Path
from contextlib import asynccontextmanager

import yfinance as yf
import pandas as pd
import numpy as np
import base64
import requests

from PIL import Image
from google import genai
from google.genai import types as genai_types

from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.types import WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton

logging.basicConfig(level=logging.INFO)

BASE_DIR = Path(__file__).resolve().parent
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
WEBAPP_URL = os.environ.get("RENDER_EXTERNAL_URL", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

gemini_client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

bot = Bot(token=BOT_TOKEN) if BOT_TOKEN else None
dp = Dispatcher()

WORKING_MODEL = None

def analyze_chart_with_gemini(image_bytes: bytes, lang: str = "uk") -> dict:
    global WORKING_MODEL
    if not GEMINI_API_KEY:
        return {"error": "GEMINI_API_KEY не налаштовано на сервері Render!"}

    lang_map = {"uk": "українською", "ru": "на русском", "en": "in English"}
    lang_str = lang_map.get(lang, "українською")

    prompt = (
        f"Проаналізуй графік бінарних опціонів (Smart Money, Price Action). Відповідь ТІЛЬКИ JSON ({lang_str}): "
        '{"direction":"BUY"|"SELL"|"PAUSE","win_prob":55..92,"exp_time":"1 хв"|"2 хв"|"3 хв"|"5 хв",'
        '"entry":"ціна або За ринком","fvg_status":"Бичачий FVG ▲"|"Ведмежий FVG ▼"|"Немає FVG",'
        '"brk_status":"Пробій опору ▲"|"Пробій підтримки ▼"|"У каналі",'
        '"pat_status":"Відкуп / Поглинання ▲"|"Відбій / Поглинання ▼"|"Без патерну",'
        '"bull_power":15..85,"reasons":["причина 1","причина 2","причина 3"]}'
    )

    b64_img = base64.b64encode(image_bytes).decode("utf-8")
    host_gl = "https://generativelanguage." + "googleapis.com"
    headers = {"Content-Type": "application/json", "x-goog-api-key": GEMINI_API_KEY.strip()}

    if WORKING_MODEL:
        models = [WORKING_MODEL]
    else:
        models = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3-flash-preview"]
        try:
            m_resp = requests.get(f"{host_gl}/v1beta/models", headers=headers, timeout=4)
            if m_resp.status_code == 200:
                avail = [
                    m["name"].replace("models/", "")
                    for m in m_resp.json().get("models", [])
                    if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in m["name"]
                ]
                avail.sort(key=lambda x: (0 if "lite" in x else 1, x))
                if avail:
                    models = avail
        except Exception:
            pass

    last_err = ""
    for model_name in models:
        url = f"{host_gl}/v1beta/models/{model_name}:generateContent"
        payload = {
            "contents": ({
                "role": "user",
                "parts": (
                    {"text": prompt},
                    {"inline_data": {"mime_type": "image/jpeg", "data": b64_img}}
                )
            },),
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": 280,
                "thinkingConfig": {"thinkingBudget": 0}
            }
        }
        try:
            r = requests.post(url, headers=headers, json=payload, timeout=12)
            data = r.json()
            if "error" in data:
                if "thinking" in str(data["error"]).lower():
                    payload["generationConfig"].pop("thinkingConfig", None)
                    r = requests.post(url, headers=headers, json=payload, timeout=12)
                    data = r.json()
                if "error" in data:
                    last_err = f"{model_name} ({r.status_code}): {data['error'].get('message', str(data['error']))}"
                    WORKING_MODEL = None
                    continue

            WORKING_MODEL = model_name
            text_out = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            s_idx = text_out.find("{")
            e_idx = text_out.rfind("}")
            if s_idx != -1 and e_idx != -1:
                text_out = text_out[s_idx:e_idx + 1]
            res = json.loads(text_out)
            exp = res.get("exp_time", "2 хв")
            if exp and exp not in str(res.get("entry", "")):
                res["entry"] = f"{res.get('entry', 'За ринком')} • ⏱ {exp}"
            return res
        except Exception as e:
            last_err = str(e)
            WORKING_MODEL = None

    return {"error": f"Помилка API: {last_err}"}

 

 
if bot:
    @dp.message(CommandStart())
    async def cmd_start(message: types.Message):
        url = WEBAPP_URL or os.environ.get("WEBAPP_URL", "https://google.com")
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📊 Відкрити PRO Термінал", web_app=WebAppInfo(url=url))]
        ])
        await message.answer(
            "🏆 <b>PRO Trader Terminal запущено!</b>\n\n"
            "Алгоритм працює <b>24/7</b> у двох режимах:\n"
            "• <b>Термінал</b> — автоаналіз валютних пар та завантаження фото\n"
            "• <b>Чат</b> — просто надішли скріншот графіка Pocket Option сюди!\n\n"
            "👇 Натисни кнопку нижче або скинь фото:",
            parse_mode="HTML",
            reply_markup=kb
        )

    @dp.message(F.photo)
    async def handle_chart_photo(message: types.Message):
        wait_msg = await message.reply("⏳ <b>Сканую графік (FVG, рівні, патерни)...</b>", parse_mode="HTML")
        try:
            photo = message.photo[-1]
            file_io = io.BytesIO()
            await bot.download(photo, destination=file_io)
            res = await asyncio.to_thread(analyze_chart_with_gemini, file_io.getvalue(), "uk")

            if "error" in res:
                await wait_msg.edit_text(f"⚠️ {res['error']}")
                return

            d = res.get("direction", "PAUSE")
            if d == "BUY":
                header = "🟢 <b>СИГНАЛ: РИНОК ВГОРУ (CALL ▲)</b>"
            elif d == "SELL":
                header = "🔴 <b>СИГНАЛ: РИНОК ВНИЗ (PUT ▼)</b>"
            else:
                header = "🟡 <b>ПАУЗА (Немає чіткого сетапу)</b>"
            reasons_text = "\n".join(f"• {r}" for r in res.get("reasons", ()))

 
            reply_text = (
                f"{header}\n\n"
                f"🎯 <b>Точність:</b> {res.get('win_prob', 50)}% | <b>Вхід:</b> {res.get('entry', 'За ринком')}\n"
                f"🧲 <b>Імбаланс:</b> {res.get('fvg_status', '-')}\n"
                f"🧱 <b>Рівні:</b> {res.get('brk_status', '-')}\n"
                f"🕯 <b>Свічки:</b> {res.get('pat_status', '-')}\n\n"
                f"<b>Аналітика:</b>\n{reasons_text}"
            )
            await wait_msg.edit_text(reply_text, parse_mode="HTML")
        except Exception as e:
            logging.error(f"Photo analysis error: {e}")
            await wait_msg.edit_text(f"❌ Помилка аналізу фото: {e}")


async def run_polling_safe(bot_instance: Bot):
    while True:
        try:
            await bot_instance.delete_webhook(drop_pending_updates=True)
            await dp.start_polling(bot_instance, handle_signals=False)
        except asyncio.CancelledError:
            break
        except Exception as e:
            logging.warning(f"Polling conflict or error, retrying in 5s: {e}")
            await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(app: FastAPI):
    polling_task = None
    if bot:
        polling_task = asyncio.create_task(run_polling_safe(bot))
    yield
    if polling_task:
        polling_task.cancel()
        try:
            await polling_task
        except asyncio.CancelledError:
            pass
        await bot.session.close()


app = FastAPI(lifespan=lifespan)


class SignalRequest(BaseModel):
    pair: str
    minutes: int
    lang: str = "uk"


TEXTS = {
    "uk": {
        "err_data": "Мало свіжих котирувань (ринок спить або низька ліквідність). Спробуйте аналіз по фото!",
        "setup_fvg_up": "Сформовано бичачий імбаланс (FVG) — великий гравець штовхає ціну вгору",
        "setup_fvg_dn": "Сформовано ведмежий імбаланс (FVG) — великий гравець тисне ціну вниз",
        "setup_brk_up": "Імпульсне пробиття рівня опору (Breakout вгору) на підвищеній силі",
        "setup_brk_dn": "Імпульсне пробиття рівня підтримки (Breakout вниз) під тиском продавців",
        "setup_pin_up": "Свічковий патерн відкупу знизу (довга нижня тінь / бичаче поглинання)",
        "setup_pin_dn": "Свічковий патерн розпродажу зверху (довга верхня тінь / ведмеже поглинання)",
        "setup_trend_up": "Чітка структура висхідного тренду: ціна закріпилась вище EMA 21 та EMA 50",
        "setup_trend_dn": "Чітка структура низхідного тренду: ціна закріпилась нижче EMA 21 та EMA 50",
        "setup_osc_up": "Перепроданість за RSI ({rsi}) + розворот Stochastic вгору — ідеальна точка відкату",
        "setup_osc_dn": "Перекупленість за RSI ({rsi}) + розворот Stochastic вниз — ідеальна точка відкату",
        "flat_warn": "Немає чіткого сетапу: ринок у боковику (флет) або сигнали суперечать. PRO-трейдер пропускає такий вхід.",
        "vol_low": "Низька (Флет)",
        "vol_mid": "Робоча",
        "vol_high": "Імпульсна",
        "fvg_none": "Немає FVG",
        "fvg_bull": "Бичачий FVG ▲",
        "fvg_bear": "Ведмежий FVG ▼",
        "brk_none": "У каналі",
        "brk_bull": "Пробій опору ▲",
        "brk_bear": "Пробій підтримки ▼",
        "pat_none": "Без патерну",
        "pat_bull": "Відкуп / Поглинання ▲",
        "pat_bear": "Відбій / Поглинання ▼"
    },
    "ru": {
        "err_data": "Мало свежих котировок (рынок закрыт или низкая ликвидность). Попробуйте анализ по фото!",
        "setup_fvg_up": "Сформирован бычий имбаланс (FVG) — крупный игрок толкает цену вверх",
        "setup_fvg_dn": "Сформирован медвежий имбаланс (FVG) — крупный игрок давит цену вниз",
        "setup_brk_up": "Импульсное пробитие уровня сопротивления (Breakout вверх)",
        "setup_brk_dn": "Импульсное пробитие уровня поддержки (Breakout вниз)",
        "setup_pin_up": "Свечной паттерн откупа снизу (длинная нижняя тень / бычье поглощение)",
        "setup_pin_dn": "Свечной паттерн распродажи сверху (длинная верхняя тень / медвежье поглощение)",
        "setup_trend_up": "Четкая структура восходящего тренда: цена выше EMA 21 и EMA 50",
        "setup_trend_dn": "Четкая структура нисходящего тренда: цена ниже EMA 21 и EMA 50",
        "setup_osc_up": "Перепроданность по RSI ({rsi}) + разворот Stochastic вверх — точка отката",
        "setup_osc_dn": "Перекупленность по RSI ({rsi}) + разворот Stochastic вниз — точка отката",
        "flat_warn": "Нет четкого сетапа: рынок в боковике (флэт) или сигналы спорят. PRO-трейдер пропускает вход.",
        "vol_low": "Низкая (Флэт)",
        "vol_mid": "Рабочая",
        "vol_high": "Импульсная",
        "fvg_none": "Нет FVG",
        "fvg_bull": "Бычий FVG ▲",
        "fvg_bear": "Медвежий FVG ▼",
        "brk_none": "В канале",
        "brk_bull": "Пробой сопротивления ▲",
        "brk_bear": "Пробой поддержки ▼",
        "pat_none": "Без паттерна",
        "pat_bull": "Откуп / Поглощение ▲",
        "pat_bear": "Отбой / Поглощение ▼"
    },
    "en": {
        "err_data": "Not enough fresh market quotes. Try Photo Analysis for OTC!",
        "setup_fvg_up": "Bullish Fair Value Gap (FVG) formed — institutional buying pressure",
        "setup_fvg_dn": "Bearish Fair Value Gap (FVG) formed — institutional selling pressure",
        "setup_brk_up": "Strong resistance breakout with momentum confirmation",
              "setup_brk_dn": "Strong support breakdown with selling pressure",
        "setup_pin_up": "Bullish rejection candle (long lower wick / bullish engulfing)",
        "setup_pin_dn": "Bearish rejection candle (long upper wick / bearish engulfing)",
        "setup_trend_up": "Clean uptrend structure: price holding above EMA 21 & EMA 50",
        "setup_trend_dn": "Clean downtrend structure: price holding below EMA 21 & EMA 50",
        "setup_osc_up": "Oversold RSI ({rsi}) + Stochastic bullish cross — high-probability bounce",
        "setup_osc_dn": "Overbought RSI ({rsi}) + Stochastic bearish cross — high-probability pullback",
        "flat_warn": "No valid setup: market is ranging (flat) or signals conflict. PRO trader skips this entry.",
        "vol_low": "Low (Flat)",
        "vol_mid": "Optimal",
        "vol_high": "High Impulse",
        "fvg_none": "No FVG",
        "fvg_bull": "Bullish FVG ▲",
        "fvg_bear": "Bearish FVG ▼",
        "brk_none": "In Range",
        "brk_bull": "Resistance Breakout ▲",
        "brk_bear": "Support Breakdown ▼",
        "pat_none": "No Pattern",
        "pat_bull": "Bullish Rejection ▲",
        "pat_bear": "Bearish Rejection ▼"
    }
}


def pro_trader_analysis(df: pd.DataFrame, t: dict):
    c = df['Close']
    o = df['Open']
    h = df['High']
    l = df['Low']
    price = float(c.iloc[-1])

    ema21 = float(c.ewm(span=21, adjust=False).mean().iloc[-1])
    ema50 = float(c.ewm(span=50, adjust=False).mean().iloc[-1])

    delta = c.diff()
    gain = delta.where(delta > 0, 0).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
    rsi = float((100 - (100 / (1 + gain / loss.replace(0, np.nan)))).fillna(50).iloc[-1])

    low14 = l.rolling(14).min()
    high14 = h.rolling(14).max()
    stoch_k_ser = 100 * ((c - low14) / (high14 - low14).replace(0, np.nan))
    stoch_k = float(stoch_k_ser.fillna(50).iloc[-1])
    stoch_d = float(stoch_k_ser.rolling(3).mean().fillna(50).iloc[-1])

    macd_ser = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    macd_sig_ser = macd_ser.ewm(span=9, adjust=False).mean()
    macd_hist = float((macd_ser - macd_sig_ser).iloc[-1])

    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    up_move = h.diff()
    down_move = -l.diff()
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)

    tr_smooth = tr.rolling(14).mean().replace(0, np.nan)
    plus_di = 100 * (plus_dm.rolling(14).mean() / tr_smooth)
    minus_di = 100 * (minus_dm.rolling(14).mean() / tr_smooth)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx = float(dx.rolling(14).mean().fillna(18).iloc[-1])

    sma20 = float(c.rolling(20).mean().iloc[-1])
    std20 = float(c.rolling(20).std().fillna(0).iloc[-1])
    bb_width = ((4 * std20) / sma20) * 100 if sma20 else 0
    if bb_width < 0.07:
        vol_label = t["vol_low"]
    elif bb_width > 0.32:
        vol_label = t["vol_high"]
    else:
        vol_label = t["vol_mid"]

    fvg_status = t["fvg_none"]
    fvg_dir = 0
    for i in range(-3, 0):
        if float(l.iloc[i]) > float(h.iloc[i - 2]):
            fvg_status = t["fvg_bull"]
            fvg_dir = 1
        elif float(h.iloc[i]) < float(l.iloc[i - 2]):
            fvg_status = t["fvg_bear"]
            fvg_dir = -1

    res_lvl = float(h.iloc[-16:-1].max())
    sup_lvl = float(l.iloc[-16:-1].min())
    brk_status = t["brk_none"]
    brk_dir = 0
    if price > res_lvl:
        brk_status = t["brk_bull"]
        brk_dir = 1
    elif price < sup_lvl:
        brk_status = t["brk_bear"]
        brk_dir = -1

    pat_status = t["pat_none"]
    pat_dir = 0
    c_open = float(o.iloc[-2])
    c_close = float(c.iloc[-2])
    c_high = float(h.iloc[-2])
    c_low = float(l.iloc[-2])
    body = abs(c_close - c_open)
    lower_wick = min(c_open, c_close) - c_low
    upper_wick = c_high - max(c_open, c_close)
    if lower_wick > body * 1.8 and lower_wick > upper_wick * 2:
        pat_status = t["pat_bull"]
        pat_dir = 1
    elif upper_wick > body * 1.8 and upper_wick > lower_wick * 2:
        pat_status = t["pat_bear"]
        pat_dir = -1

    bull_points = 0.0
    bear_points = 0.0
    reasons = list()
 

    if fvg_dir == 1:
        bull_points += 3.0
        reasons.append(t["setup_fvg_up"])
    elif fvg_dir == -1:
        bear_points += 3.0
        reasons.append(t["setup_fvg_dn"])

    if brk_dir == 1:
        bull_points += 2.5
        reasons.append(t["setup_brk_up"])
    elif brk_dir == -1:
        bear_points += 2.5
        reasons.append(t["setup_brk_dn"])

    if pat_dir == 1:
        bull_points += 2.0
        reasons.append(t["setup_pin_up"])
    elif pat_dir == -1:
        bear_points += 2.0
        reasons.append(t["setup_pin_dn"])

    if price > ema21 > ema50 and macd_hist > 0:
        bull_points += 2.5
        reasons.append(t["setup_trend_up"])
    elif price < ema21 < ema50 and macd_hist < 0:
        bear_points += 2.5
        reasons.append(t["setup_trend_dn"])

    if rsi < 38 and stoch_k > stoch_d and stoch_k < 45:
        bull_points += 2.5
        reasons.append(t["setup_osc_up"].format(rsi=round(rsi, 1)))
    elif rsi > 62 and stoch_k < stoch_d and stoch_k > 55:
        bear_points += 2.5
        reasons.append(t["setup_osc_dn"].format(rsi=round(rsi, 1)))

    net = bull_points - bear_points
    bull_power = int(min(96, max(4, 50 + net * 6)))

    if bb_width < 0.04 or abs(net) < 2.5 or (bull_points > 0 and bear_points > 0 and abs(net) < 3.0):
        direction = "PAUSE"
        win_prob = 50
        reasons = [t["flat_warn"]]
    elif net >= 2.5:
        direction = "BUY"
        win_prob = min(94, int(76 + net * 2.2))
    else:
        direction = "SELL"
        win_prob = min(94, int(76 + abs(net) * 2.2))

    chart_data = [float(x) for x in c.tail(25).tolist()]

    return {
        "direction": direction,
        "win_prob": win_prob,
        "price": price,
        "rsi": round(rsi, 1),
        "adx": round(adx, 1),
        "volatility": vol_label,
        "bull_power": bull_power,
        "fvg_status": fvg_status,
        "brk_status": brk_status,
        "pat_status": pat_status,
        "chart": chart_data,
        "reasons": reasons[:3]
    }


@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    html_path = BASE_DIR / "index.html"
    if not html_path.exists():
        return HTMLResponse("<h1>index.html не знайдено на сервері</h1>", status_code=404)
    return HTMLResponse(
        content=html_path.read_text(encoding="utf-8"),
        headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"}
    )


def fetch_market_data(ticker: str, period: str, interval: str) -> pd.DataFrame:
    return yf.download(ticker, period=period, interval=interval, progress=False)


@app.post("/api/signal")
async def get_signal(req: SignalRequest):
    t = TEXTS.get(req.lang, TEXTS["uk"])
    ticker = req.pair.replace("/", "") + "=X"
    interval = "1m" if req.minutes <= 5 else "5m"
    period = "2d" if interval == "1m" else "5d"

    try:
        df = await asyncio.to_thread(fetch_market_data, ticker, period, interval)
        if df is None or df.empty or len(df) < 55:
            return {"error": t["err_data"]}
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        res = pro_trader_analysis(df, t)
        decimals = 3 if "JPY" in req.pair else 5
        res["entry"] = round(res["price"], decimals)
        return res
    except Exception as e:
        logging.error(f"Error analyzing {ticker}: {e}")
        return {"error": f"Server error: {str(e)}"}


@app.post("/api/analyze-photo")
async def analyze_photo_api(file: UploadFile = File(...), lang: str = Form("uk")):
    try:
        image_bytes = await file.read()
        res = await asyncio.to_thread(analyze_chart_with_gemini, image_bytes, lang)
        return res
    except Exception as e:
        logging.error(f"API photo error: {e}")
        return {"error": f"AI Error: {str(e)}"}


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 10000))
    uvicorn.run(app, host="0.0.0.0", port=port)
  
