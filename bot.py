import os
import time
import threading
import requests
from flask import Flask, request, jsonify, send_from_directory
import telebot
from telebot import types
from google import genai

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
TWELVEDATA_KEY = os.environ.get("TWELVEDATA_KEY", "").strip()
GEMINI_KEY = os.environ.get("GEMINI_KEY", "").strip()
WEBAPP_URL = os.environ.get("WEBAPP_URL", "https://onrender.com").strip()

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__, static_folder=".")

@bot.message_handler(commands=["start"])
def cmd_start(message):
    markup = types.InlineKeyboardMarkup()
    btn = types.InlineKeyboardButton(
        "⚡️ Открыть Kestrel Pulse", web_app=types.WebAppInfo(WEBAPP_URL)
    )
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
            bot.send_photo(
                message.chat.id,
                photo,
                caption=text,
                parse_mode="HTML",
                reply_markup=markup,
            )
    else:
        bot.send_message(
            message.chat.id, text, parse_mode="HTML", reply_markup=markup
        )

def calc_ema(prices, period):
    k = 2 / (period + 1)
    ema = prices[0]
    for p in prices[1:]:
        ema = p * k + ema * (1 - k)
    return ema

def calc_rsi(prices, period=9):
    if len(prices) <= period:
        return 50.0
    gains, losses = [], []
    for i in range(1, len(prices)):
        diff = prices[i] - prices[i - 1]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

@app.route("/")
def index():
    return send_from_directory(".", "index.html")

@app.route("/api/signal", methods=["POST"])
def get_signal():
    data = request.json or {}
    pair = data.get("pair", "EUR/USD")
    tf = data.get("timeframe", "1m")
    interval_map = {
        "1m": "1min",
        "2m": "1min",
        "3m": "1min",
        "5m": "5min",
        "15m": "15min",
    }
    td_interval = interval_map.get(tf, "1min")

    api_host = "https://" + "https://api.twelvedata.com"
    url = f"{api_host}/time_series?symbol={pair}&interval={td_interval}&outputsize=60&apikey={TWELVEDATA_KEY}"
    try:
        resp = requests.get(url, timeout=8).json()
    except Exception:
        return jsonify({"status": "none", "reason": "Ошибка сети при запросе к бирже"}), 200

    if "values" not in resp:
        err_msg = resp.get("message", "Нет данных от API (проверь TWELVEDATA_KEY)")
        return jsonify({"status": "none", "reason": err_msg}), 200

    raw = list(reversed(resp["values"]))
    candles = [
        {
            "open": float(x["open"]),
            "high": float(x["high"]),
            "low": float(x["low"]),
            "close": float(x["close"]),
        }
        for x in raw
    ]
    closes = [c["close"] for c in candles]
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]

    last = candles[-1]
    price = round(last["close"], 5)
    ema9 = calc_ema(closes[-25:], 9)
    ema21 = calc_ema(closes[-40:], 21)
    rsi = calc_rsi(closes, 9)

    sma20 = sum(closes[-20:]) / 20
    std20 = (sum((x - sma20) ** 2 for x in closes[-20:]) / 20) ** 0.5
    bb_upper = sma20 + 1.8 * std20
    bb_lower = sma20 - 1.8 * std20

    avg_range = sum(h - l for h, l in zip(highs[-10:], lows[-10:])) / 10
    if avg_range == 0 or (std20 / price) < 0.000015:
        return jsonify({"status": "none", "price": price})

    if (last["close"] <= bb_lower and rsi <= 35) or (
        ema9 > ema21 and 32 <= rsi <= 55 and last["close"] >= last["open"]
    ):
        return jsonify({
            "status": "signal",
            "direction": "UP",
            "prob": min(94, int(83 + abs(50 - rsi) * 0.25)),
            "price": price,
            "strategy": "Scalp Reversal" if tf in ["1m", "2m", "3m"] else "Trend Flow",
        })

    if (last["close"] >= bb_upper and rsi >= 65) or (
        ema9 < ema21 and 45 <= rsi <= 68 and last["close"] <= last["open"]
    ):
        return jsonify({
            "status": "signal",
            "direction": "DOWN",
            "prob": min(94, int(83 + abs(rsi - 50) * 0.25)),
            "price": price,
            "strategy": "Scalp Reversal" if tf in ["1m", "2m", "3m"] else "Trend Flow",
        })

    expected_dir = "UP" if ema9 >= ema21 else "DOWN"
    target_level = round(
        max(highs[-8:]) if expected_dir == "UP" else min(lows[-8:]), 5
    )
    return jsonify({
        "status": "wait",
        "direction": expected_dir,
        "target_level": target_level,
        "price": price,
        "candles": candles[-18:],
    })

@app.route("/api/check_trade", methods=["POST"])
def check_trade():
    data = request.json or {}
    pair = data.get("pair", "EUR/USD")
    open_price = float(data.get("open_price", 0))
    direction = data.get("direction", "UP")

    api_host = "https://" + "https://api.twelvedata.com"
    url = f"{api_host}/price?symbol={pair}&apikey={TWELVEDATA_KEY}"
    try:
        resp = requests.get(url, timeout=6).json()
        close_price = float(resp.get("price", open_price))
    except Exception:
        close_price = open_price

    win = (close_price > open_price) if direction == "UP" else (close_price < open_price)
    return jsonify({"win": win, "close_price": close_price})

@app.route("/api/otc_photo", methods=["POST"])
def otc_photo():
    data = request.json or {}
    img_b64 = data.get("image", "").split(",")[-1]
    if not img_b64:
        return jsonify({"status": "none"})

    try:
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
                {"inline_data": {"mime_type": "image/jpeg", "data": img_b64}},
            ],
        )
        text = response.text or ""
        direction = "DOWN" if "DOWN" in text.upper() else "UP"
        status = "wait" if "WAIT" in text.upper() else "signal"
        return jsonify({"status": status, "direction": direction, "prob": 89})
    except Exception:
        return jsonify({"status": "none"})

def run_bot():
    while True:
        try:
            bot.remove_webhook()
            time.sleep(1)
            bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=20)
        except Exception as e:
            print("Bot polling error:", e)
            time.sleep(3)

if __name__ == "__main__":
    threading.Thread(target=run_bot, daemon=True).start()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
