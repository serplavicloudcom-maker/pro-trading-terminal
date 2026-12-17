import os
import time
import base64
import threading
import requests
import numpy as np
import pandas as pd
from flask import Flask, request, jsonify, send_from_directory
import telebot
from telebot import types
from google import genai

BOT_TOKEN = os.environ.get("BOT_TOKEN", "YOUR_BOT_TOKEN")
TWELVEDATA_KEY = os.environ.get("TWELVEDATA_KEY", "YOUR_TWELVEDATA_KEY")
GEMINI_KEY = os.environ.get("GEMINI_KEY", "YOUR_GEMINI_KEY")
WEBAPP_URL = os.environ.get("WEBAPP_URL", "https://onrender.com")

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__, static_folder=".")

@bot.message_handler(commands=["start"])
def cmd_start(message):
    markup = types.InlineKeyboardMarkup()
    btn = types.InlineKeyboardButton("⚡️ Открыть Kestrel Pulse", web_app=types.WebAppInfo(WEBAPP_URL))
    markup.add(btn)
    text = (
        "🔥 <b>Главное меню | Kestrel Pulse</b>\n\n"
        "Добро пожаловать в торговый терминал нового поколения. Ты находишься в официальном боте "
        "<b>Kestrel Pulse</b> — твоем помощнике для анализа рынка и поиска точных точек входа.\n\n"
        "<b>Что внутри приложения:</b>\n"
        "⚡️ Сигналы Форекс + график ожидания точки входа\n"
        "📸 Анализ ОТС-графиков Pocket Option по фото\n"
        "💰 Автоматический трекер прибыли и винрейта\n\n"
        "👇 <i>Жми на кнопку ниже, чтобы запустить терминал:</i>"
    )
    if os.path.exists("banner.jpg"):
        with open("banner.jpg", "rb") as photo:
            bot.send_photo(message.chat.id, photo, caption=text, parse_mode="HTML", reply_markup=markup)
    else:
        bot.send_message(message.chat.id, text, parse_mode="HTML", reply_markup=markup)

def compute_indicators(df):
    close = df["close"]
    high = df["high"]
    low = df["low"]

    df["ema9"] = close.ewm(span=9, adjust=False).mean()
    df["ema21"] = close.ewm(span=21, adjust=False).mean()
    df["ema50"] = close.ewm(span=50, adjust=False).mean()

    delta = close.diff()
    gain = delta.clip(lower=0).rolling(9).mean()
    loss = (-delta.clip(upper=0)).rolling(9).mean()
    rs = gain / loss.replace(0, np.nan)
    df["rsi"] = 100 - (100 / (1 + rs))

    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()
    df["bb_upper"] = sma20 + 2 * std20
    df["bb_lower"] = sma20 - 2 * std20

    tr1 = high - low
    tr2 = (high - close.shift()).abs()
    tr3 = (low - close.shift()).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(14).mean()
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    plus_di = 100 * pd.Series(plus_dm).rolling(14).mean() / atr
    minus_di = 100 * pd.Series(minus_dm).rolling(14).mean() / atr
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    df["adx"] = dx.rolling(14).mean()
    return df

@app.route("/")
def index():
    return send_from_directory(".", "index.html")

@app.route("/api/signal", methods=["POST"])
def get_signal():
    data = request.json or {}
    pair = data.get("pair", "EUR/USD")
    tf = data.get("timeframe", "1m")
    interval_map = {"1m": "1min", "2m": "1min", "3m": "1min", "5m": "5min", "15m": "15min"}
    td_interval = interval_map.get(tf, "1min")

    url = f"https://twelvedata.com{pair}&interval={td_interval}&outputsize=60&apikey={TWELVEDATA_KEY}"
    resp = requests.get(url, timeout=8).json()
    if "values" not in resp:
        return jsonify({"status": "none", "reason": "API limit or pair closed"}), 200

    df = pd.DataFrame(resp["values"]).iloc[::-1].reset_index(drop=True)
    for col in ["open", "high", "low", "close"]:
        df[col] = df[col].astype(float)

    df = compute_indicators(df)
    last = df.iloc[-1]
    candles = df[["open", "high", "low", "close"]].tail(18).to_dict(orient="records")
    price = round(last["close"], 5)
    adx = float(last["adx"]) if not np.isnan(last["adx"]) else 22.0
    rsi = float(last["rsi"]) if not np.isnan(last["rsi"]) else 50.0

    # 1. Красный свет: жесткий флет
    if adx < 17:
        return jsonify({"status": "none", "price": price})

    # 2. Зеленый свет: готовый сигнал ВВЕРХ / ВНИЗ
    if (last["close"] <= last["bb_lower"] and rsi <= 28) or (last["ema9"] > last["ema21"] and 35 <= rsi <= 48 and last["close"] > last["open"]):
        return jsonify({
            "status": "signal",
            "direction": "UP",
            "prob": min(94, int(82 + (30 - min(rsi, 30)) * 0.4)),
            "price": price,
            "strategy": "Scalp Reversal" if tf in ["1m", "2m", "3m"] else "Trend Flow"
        })

    if (last["close"] >= last["bb_upper"] and rsi >= 72) or (last["ema9"] < last["ema21"] and 52 <= rsi <= 65 and last["close"] < last["open"]):
        return jsonify({
            "status": "signal",
            "direction": "DOWN",
            "prob": min(94, int(82 + (max(rsi, 70) - 70) * 0.4)),
            "price": price,
            "strategy": "Scalp Reversal" if tf in ["1m", "2m", "3m"] else "Trend Flow"
        })

    # 3. Желтый свет: ожидание пробития / точки входа + график
    expected_dir = "UP" if last["ema9"] >= last["ema21"] else "DOWN"
    target_level = round(df["high"].tail(10).max() if expected_dir == "UP" else df["low"].tail(10).min(), 5)
    return jsonify({
        "status": "wait",
        "direction": expected_dir,
        "target_level": target_level,
        "price": price,
        "candles": candles
    })

@app.route("/api/check_trade", methods=["POST"])
def check_trade():
    data = request.json or {}
    pair = data.get("pair", "EUR/USD")
    open_price = float(data.get("open_price", 0))
    direction = data.get("direction", "UP")

    url = f"https://twelvedata.com{pair}&apikey={TWELVEDATA_KEY}"
    resp = requests.get(url, timeout=6).json()
    close_price = float(resp.get("price", open_price))
    win = (close_price > open_price) if direction == "UP" else (close_price < open_price)
    return jsonify({"win": win, "close_price": close_price})

@app.route("/api/otc_photo", methods=["POST"])
def otc_photo():
    data = request.json or {}
    img_b64 = data.get("image", "").split(",")[-1]
    if not img_b64:
        return jsonify({"status": "none"})

    client = genai.Client(api_key=GEMINI_KEY)
    prompt = (
        "Analyze this binary options candlestick chart screenshot. "
        "Return strictly JSON with keys: "
        '{"status": "signal" or "wait" or "none", "direction": "UP" or "DOWN", "prob": 85..93}. '
        "Check last 10 candles, support/resistance levels, and wicks."
    )
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[
            prompt,
            {"inline_data": {"mime_type": "image/jpeg", "data": img_b64}}
        ]
    )
    text = response.text
    direction = "DOWN" if "DOWN" in text.upper() else "UP"
    status = "wait" if "WAIT" in text.upper() else "signal"
    return jsonify({"status": status, "direction": direction, "prob": 89})

def run_bot():
    bot.infinity_polling(skip_pending=True)

if __name__ == "__main__":
    threading.Thread(target=run_bot, daemon=True).start()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
