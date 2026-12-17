import os
import time
import threading
import yfinance as yf
from flask import Flask, request, jsonify, send_from_directory
import telebot
from telebot import types
from google import genai

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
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
            bot.send_photo(message.chat.id, photo, caption=text, parse_mode="HTML", reply_markup=markup)
    else:
        bot.send_message(message.chat.id, text, parse_mode="HTML", reply_markup=markup)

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

    yf_symbol = pair.replace("/", "") + "=X"
    yf_interval = "5m" if tf in ["5m", "15m"] else "1m"

    try:
        df = yf.download(tickers=yf_symbol, period="1d", interval=yf_interval, progress=False)
    except Exception as e:
        return jsonify({"status": "none", "reason": f"Ошибка котировок: {e}"}), 200

    if df is None or df.empty or len(df) < 25:
        return jsonify({"status": "none", "reason": "Биржа сейчас закрыта или нет свечей по этой паре"}), 200

    candles = []
    for _, row in df.tail(60).iterrows():
        o = float(row["Open"].iloc[0]) if hasattr(row["Open"], "iloc") else float(row["Open"])
        h = float(row["High"].iloc[0]) if hasattr(row["High"], "iloc") else float(row["High"])
        l = float(row["Low"].iloc[0]) if hasattr(row["Low"], "iloc") else float(row["Low"])
        c = float(row["Close"].iloc[0]) if hasattr(row["Close"], "iloc") else float(row["Close"])
        candles.append({"open": o, "high": h, "low": l, "close": c})

    closes = [c["close"] for c in candles]
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]

    last = candles[-1]
    price = round(last["close"], 5)
    ema9 = calc_ema(closes[-25:], 9)
    ema21 = calc_ema(closes[-40:], 21)
    rsi = round(calc_rsi(closes, 9), 1)

    sma20 = sum(closes[-20:]) / 20
    std20 = (sum((x - sma20) ** 2 for x in closes[-20:]) / 20) ** 0.5
    bb_upper = round(sma20 + 1.8 * std20, 5)
    bb_lower = round(sma20 - 1.8 * std20, 5)

    sup_level = round(min(lows[-15:]), 5)
    res_level = round(max(highs[-15:]), 5)

    avg_range = sum(h - l for h, l in zip(highs[-10:], lows[-10:])) / 10
    if avg_range == 0 or (std20 / price) < 0.00001:
        return jsonify({"status": "none", "price": price, "reason": "Рынок во флэте (узкий коридор). Пропустите вход!"})

    if (last["close"] <= bb_lower and rsi <= 36) or (
        ema9 > ema21 and 30 <= rsi <= 58 and last["close"] >= last["open"]
    ):
        why = (
            f"Цена оттолкнулась от нижней границы Боллинджера ({bb_lower}), RSI={rsi} (зона перепроданности)."
            if last["close"] <= bb_lower
            else f"Бычий импульс: быстрая EMA(9) выше EMA(21), RSI={rsi} подтверждает рост к уровню {res_level}."
        )
        return jsonify({
            "status": "signal",
            "direction": "UP",
            "prob": min(94, int(84 + abs(50 - rsi) * 0.25)),
            "price": price,
            "target_level": res_level,
            "sup_level": sup_level,
            "res_level": res_level,
            "reason": why,
            "candles": candles[-40:],
        })

    if (last["close"] >= bb_upper and rsi >= 64) or (
        ema9 < ema21 and 42 <= rsi <= 70 and last["close"] <= last["open"]
    ):
        why = (
            f"Цена упёрлась в верхнюю границу Боллинджера ({bb_upper}), RSI={rsi} (перекупленность, ждём откат)."
            if last["close"] >= bb_upper
            else f"Медвежий тренд: EMA(9) ниже EMA(21), RSI={rsi} указывает на давление продавцов к {sup_level}."
        )
        return jsonify({
            "status": "signal",
            "direction": "DOWN",
            "prob": min(94, int(84 + abs(rsi - 50) * 0.25)),
            "price": price,
            "target_level": sup_level,
            "sup_level": sup_level,
            "res_level": res_level,
            "reason": why,
            "candles": candles[-40:],
        })

    expected_dir = "UP" if ema9 >= ema21 else "DOWN"
    target_level = res_level if expected_dir == "UP" else sup_level
    why = f"Цена консолидируется в диапазоне {sup_level} – {res_level} (RSI={rsi}). Ждём импульсного пробития уровня {target_level}."
    return jsonify({
        "status": "wait",
        "direction": expected_dir,
        "target_level": target_level,
        "sup_level": sup_level,
        "res_level": res_level,
        "price": price,
        "reason": why,
        "candles": candles[-40:],
    })

@app.route("/api/check_trade", methods=["POST"])
def check_trade():
    data = request.json or {}
    pair = data.get("pair", "EUR/USD")
    open_price = float(data.get("open_price", 0))
    direction = data.get("direction", "UP")

    yf_symbol = pair.replace("/", "") + "=X"
    try:
        df = yf.download(tickers=yf_symbol, period="1d", interval="1m", progress=False)
        last_close = df["Close"].iloc[-1]
        close_price = float(last_close.iloc[0]) if hasattr(last_close, "iloc") else float(last_close)
    except Exception:
        close_price = open_price

    win = (close_price > open_price) if direction == "UP" else (close_price < open_price)
    return jsonify({"win": win, "close_price": close_price})

@app.route("/api/otc_photo", methods=["POST"])
def otc_photo():
    data = request.json or {}
    img_b64 = data.get("image", "").split(",")[-1]
    if not img_b64:
        return jsonify({"status": "none", "reason": "Фото не передано"})

    try:
        client = genai.Client(api_key=GEMINI_KEY)
        prompt = (
            "Analyze this binary options candlestick chart screenshot. "
            "First line: reply strictly UP or DOWN. "
            "Second line: reply strictly SIGNAL or WAIT. "
            "Third line: write 1 short sentence in Russian explaining why (levels, trend, candles)."
        )
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[
                prompt,
                {"inline_data": {"mime_type": "image/jpeg", "data": img_b64}},
            ],
        )
        lines = [line.strip() for line in (response.text or "").splitlines() if line.strip()]
        first = lines[0].upper() if len(lines) > 0 else "UP"
        second = lines[1].upper() if len(lines) > 1 else "SIGNAL"
        reason = lines[2] if len(lines) > 2 else "Анализ свечного паттерна и уровней на скриншоте."

        direction = "DOWN" if "DOWN" in first else "UP"
        status = "wait" if "WAIT" in second else "signal"
        return jsonify({"status": status, "direction": direction, "prob": 89, "reason": reason})
    except Exception as e:
        return jsonify({"status": "none", "reason": f"Ошибка AI фото: {e}"})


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
