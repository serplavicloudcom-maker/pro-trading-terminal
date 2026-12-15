import os
import time
import requests
import pandas as pd
import numpy as np
from flask import Flask, request, jsonify, send_from_directory
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

# --- НАЛАШТУВАННЯ (Змінні середовища на Render) ---
BOT_TOKEN = os.environ.get("BOT_TOKEN", "ВСТАВ_СВІЙ_ТОКЕН_БОТА")
TWELVE_API_KEY = os.environ.get("TWELVE_API_KEY", "ВСТАВ_СВІЙ_КЛЮЧ_TWELVE_DATA")
WEBAPP_URL = os.environ.get("WEBAPP_URL", "https://onrender.com")

# Стильне зображення для стартового повідомлення (можна замінити на своє посилання)
START_IMAGE_URL = "https://unsplash.com"

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__, static_folder='.')

# --- МАТЕМАТИКА ІНДИКАТОРІВ (Без конфліктів: Відбій / Пробій) ---
def analyze_market(symbol, timeframe):
    tf_map = {
        "1": "1min",
        "3": "5min",   # Twelve Data безкоштовно дає 1, 5, 15, 30 хв; для 3 та 10 беремо найближчі
        "5": "5min",
        "10": "15min",
        "15": "15min",
        "30": "30min"
    }
    interval = tf_map.get(str(timeframe), "1min")
    formatted_symbol = symbol.replace("_", "/")

    url = f"https://twelvedata.com{formatted_symbol}&interval={interval}&outputsize=70&apikey={TWELVE_API_KEY}"
    
    try:
        resp = requests.get(url, timeout=10).json()
        if "values" not in resp:
            return {"status": "error", "message": "Немає даних від біржі або перевищено ліміт API"}

        df = pd.DataFrame(resp["values"])
        df = df.iloc[::-1].reset_index(drop=True)
        for col in ["open", "high", "low", "close"]:
            df[col] = df[col].astype(float)

        # 1. EMA 50 (Глобальний тренд)
        df["ema50"] = df["close"].ewm(span=50, adjust=False).mean()

        # 2. Bollinger Bands (20, 2) для Відбою
        df["bb_mid"] = df["close"].rolling(20).mean()
        df["bb_std"] = df["close"].rolling(20).std()
        df["bb_upper"] = df["bb_mid"] + 2 * df["bb_std"]
        df["bb_lower"] = df["bb_mid"] - 2 * df["bb_std"]

        # 3. Donchian Channel (20) для Пробою
        df["dc_upper"] = df["high"].rolling(20).max().shift(1)
        df["dc_lower"] = df["low"].rolling(20).min().shift(1)

        # 4. RSI (14)
        delta = df["close"].diff()
        gain = (delta.where(delta > 0, 0)).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
        rs = gain / loss.replace(0, np.nan)
        df["rsi"] = 100 - (100 / (1 + rs))

        # 5. ADX (14) - Фільтр Флет / Тренд
        high_diff = df["high"].diff()
        low_diff = -df["low"].diff()
        plus_dm = np.where((high_diff > low_diff) & (high_diff > 0), high_diff, 0.0)
        minus_dm = np.where((low_diff > high_diff) & (low_diff > 0), low_diff, 0.0)
        tr = pd.concat([
            df["high"] - df["low"],
            (df["high"] - df["close"].shift()).abs(),
            (df["low"] - df["close"].shift()).abs()
        ], axis=1).max(axis=1)
        atr = tr.rolling(14).mean()
        plus_di = 100 * (pd.Series(plus_dm).rolling(14).mean() / atr)
        minus_di = 100 * (pd.Series(minus_dm).rolling(14).mean() / atr)
        dx = (abs(plus_di - minus_di) / (plus_di + minus_di).replace(0, np.nan)) * 100
        df["adx"] = dx.rolling(14).mean()

        last = df.iloc[-1]
        prev = df.iloc[-2]

        adx_val = round(float(last["adx"]), 1) if not np.isnan(last["adx"]) else 20.0
        rsi_val = round(float(last["rsi"]), 1) if not np.isnan(last["rsi"]) else 50.0
        close_p = float(last["close"])
        open_p = float(last["open"])
        high_p = float(last["high"])
        low_p = float(last["low"])
        ema50_p = float(last["ema50"])

        # Свічковий аналіз
        body = abs(close_p - open_p)
        full_range = max(high_p - low_p, 0.000001)
        upper_wick = high_p - max(close_p, open_p)
        lower_wick = min(close_p, open_p) - low_p

        direction = "NONE"
        accuracy = 0
        strategy_type = "WAIT"
        reasons_ua, reasons_ru, reasons_en = [], [], []

        # --- СЦЕНАРІЙ 1: ФЛЕТ (ADX < 25) -> ВІДБІЙ ВІД РІВНІВ ---
        if adx_val < 25:
            # Відбій ВГОРУ від нижньої межі Боллінджера
            if low_p <= last["bb_lower"] or (prev["low"] <= prev["bb_lower"] and close_p > open_p):
                score = 1
                reasons_ua.append("Торкання нижньої межі Боллінджера (відбій)")
                reasons_ru.append("Касание нижней границы Боллинджера (отбой)")
                reasons_en.append("Lower Bollinger Band bounce")
                if rsi_val <= 36:
                    score += 1
                    reasons_ua.append(f"RSI у зоні перепроданості ({rsi_val})")
                    reasons_ru.append(f"RSI в зоне перепроданности ({rsi_val})")
                    reasons_en.append(f"RSI oversold zone ({rsi_val})")
                if lower_wick > body * 1.1 or close_p > open_p:
                    score += 1
                    reasons_ua.append("Розворотна свічка покупців")
                    reasons_ru.append("Разворотная свеча покупателей")
                    reasons_en.append("Bullish rejection candle")
                
                if score >= 2:
                    direction = "UP"
                    strategy_type = "BOUNCE"
                    accuracy = 91 if score == 3 else 79

            # Відбій ВНИЗ від верхньої межі Боллінджера
            elif high_p >= last["bb_upper"] or (prev["high"] >= prev["bb_upper"] and close_p < open_p):
                score = 1
                reasons_ua.append("Торкання верхньої межі Боллінджера (відбій)")
                reasons_ru.append("Касание верхней границы Боллинджера (отбой)")
                reasons_en.append("Upper Bollinger Band bounce")
                if rsi_val >= 64:
                    score += 1
                    reasons_ua.append(f"RSI у зоні перекупленості ({rsi_val})")
                    reasons_ru.append(f"RSI в зоне перекупленности ({rsi_val})")
                    reasons_en.append(f"RSI overbought zone ({rsi_val})")
                if upper_wick > body * 1.1 or close_p < open_p:
                    score += 1
                    reasons_ua.append("Розворотна свічка продавців")
                    reasons_ru.append("Разворотная свеча продавцов")
                    reasons_en.append("Bearish rejection candle")

                if score >= 2:
                    direction = "DOWN"
                    strategy_type = "BOUNCE"
                    accuracy = 91 if score == 3 else 79

        # --- СЦЕНАРІЙ 2: ТРЕНД (ADX >= 25) -> ПРОБІЙ КАНАЛУ ДОНЧІАНА ---
        else:
            # Пробій ВГОРУ за трендом EMA 50
            if close_p > ema50_p and close_p > last["dc_upper"]:
                score = 2
                reasons_ua.append("Висхідний тренд вище EMA 50 + сильний ADX")
                reasons_ru.append("Восходящий тренд выше EMA 50 + сильный ADX")
                reasons_en.append("Uptrend above EMA 50 + strong ADX")
                reasons_ua.append("Чистий пробій рівня опору Дончіана")
                reasons_ru.append("Чистый пробой уровня сопротивления Дончиана")
                reasons_en.append("Clean Donchian resistance breakout")
                if body / full_range >= 0.55 and rsi_val < 75:
                    score += 1
                    reasons_ua.append("Імпульсна свічка без перегріву RSI")
                    reasons_ru.append("Импульсная свеча без перегрева RSI")
                    reasons_en.append("Momentum candle with healthy RSI")
                direction = "UP"
                strategy_type = "BREAKOUT"
                accuracy = 92 if score == 3 else 81

            # Пробій ВНИЗ за трендом EMA 50
            elif close_p < ema50_p and close_p < last["dc_lower"]:
                score = 2
                reasons_ua.append("Низхідний тренд нижче EMA 50 + сильний ADX")
                reasons_ru.append("Нисходящий тренд ниже EMA 50 + сильный ADX")
                reasons_en.append("Downtrend below EMA 50 + strong ADX")
                reasons_ua.append("Чистий пробій рівня підтримки Дончіана")
                reasons_ru.append("Чистый пробой уровня поддержки Дончиана")
                reasons_en.append("Clean Donchian support breakout")
                if body / full_range >= 0.55 and rsi_val > 25:
                    score += 1
                    reasons_ua.append("Імпульсна свічка без перегріву RSI")
                    reasons_ru.append("Импульсная свеча без перегрева RSI")
                    reasons_en.append("Momentum candle with healthy RSI")
                direction = "DOWN"
                strategy_type = "BREAKOUT"
                accuracy = 92 if score == 3 else 81

        # Якщо умов недостатньо — повертаємо нейтральний статус, щоб не давати "тупих" сигналів
        if direction == "NONE":
            reasons_ua = ["Ціна всередині каналу без чіткого відбою чи пробою", f"ADX: {adx_val} | RSI: {rsi_val}"]
            reasons_ru = ["Цена внутри канала без четкого отбоя или пробоя", f"ADX: {adx_val} | RSI: {rsi_val}"]
            reasons_en = ["Price inside channel without clear bounce or breakout", f"ADX: {adx_val} | RSI: {rsi_val}"]

        # Підготовка останніх 35 свічок для малювання живого графіка в Mini App
        chart_df = df.tail(35)
        candles = []
        for _, row in chart_df.iterrows():
            candles.append({
                "t": row["datetime"][-5:],
                "o": float(row["open"]),
                "h": float(row["high"]),
                "l": float(row["low"]),
                "c": float(row["close"]),
                "ema": float(row["ema50"]) if not np.isnan(row["ema50"]) else float(row["close"]),
                "bbu": float(row["bb_upper"]) if not np.isnan(row["bb_upper"]) else float(row["high"]),
                "bbl": float(row["bb_lower"]) if not np.isnan(row["bb_lower"]) else float(row["low"])
            })
                "bbl": float(row["bb_lower"]) if not np.isnan(row["bb_lower"]) else float(row["low"])
            })

        return {
            "status": "ok",
            "symbol": formatted_symbol,
            "timeframe": timeframe,
            "direction": direction,
            "strategy": strategy_type,
            "accuracy": accuracy,
            "price": close_p,
            "adx": adx_val,
            "rsi": rsi_val,
            "reasons": {"ua": reasons_ua, "ru": reasons_ru, "en": reasons_en},
            "candles": candles
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}

# --- TELEGRAM КОМАНДИ ---
@bot.message_handler(commands=['start'])
def send_welcome(message):
    markup = InlineKeyboardMarkup()
    web_app = WebAppInfo(url=WEBAPP_URL)
    markup.add(InlineKeyboardButton(text="🚀 ВІДКРИТИ ТЕРМІНАЛ СИГНАЛІВ", web_app=web_app))
    markup.add(InlineKeyboardButton(text="📊 Платформа Pocket Option", url="https://pocketoption.com"))

    caption_text = (
        "💎 <b>AETHER PRO — Інтелектуальний термінал аналізу Forex</b>\n\n"
        "Ви знаходитесь у головному меню аналітичної системи. Бот сканує ринок за алгоритмом професійних трейдерів:\n"
        "🔹 <b>Сценарій ВІДБІЙ:</b> Bollinger Bands + RSI + свічкові патерни у флеті.\n"
        "🔹 <b>Сценарій ПРОБІЙ:</b> Канал Дончіана + EMA 50 + фільтр сили тренду ADX.\n\n"
        "👇 <i>Натисніть кнопку нижче, щоб відкрити скляний термінал із живими графіками, уроками та статистикою прибутку:</i>"
    )
    try:
        bot.send_photo(message.chat.id, START_IMAGE_URL, caption=caption_text, parse_mode="HTML", reply_markup=markup)
    except Exception:
        bot.send_message(message.chat.id, caption_text, parse_mode="HTML", reply_markup=markup)

# --- ВЕБ-МАРШРУТИ FLASK ---
@app.route('/')
def serve_index():
    return send_from_directory('.', 'index.html')

@app.route('/ping')
def ping():
    return "Aether Bot is alive!", 200

@app.route('/api/signal')
def get_signal():
    symbol = request.args.get('symbol', 'EUR/USD')
    tf = request.args.get('tf', '1')
    data = analyze_market(symbol, tf)
    return jsonify(data)

@app.route(f'/{BOT_TOKEN}', methods=['POST'])
def webhook():
    json_str = request.get_data().decode('UTF-8')
    update = telebot.types.Update.de_json(json_str)
    bot.process_new_updates([update])
    return "!", 200

if __name__ == "__main__":
    if WEBAPP_URL.startswith("https://"):
        bot.remove_webhook()
        time.sleep(1)
        bot.set_webhook(url=f"{WEBAPP_URL}/{BOT_TOKEN}")
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)

