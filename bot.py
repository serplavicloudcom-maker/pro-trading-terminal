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


def analyze_chart_with_gemini(image_bytes: bytes, lang: str = "uk") -> dict:
    if not gemini_client:
        return {"error": "GEMINI_API_KEY не налаштовано на сервері Render!"}

    lang_map = {"uk": "українською мовою", "ru": "на русском языке", "en": "in English"}
    lang_str = lang_map.get(lang, "українською мовою")

    prompt = f"""
    Ти інституційний трейдер бінарних опціонів (Pocket Option / OTC) та експерт із технічного аналізу (Smart Money, Price Action).
    Проаналізуй скріншот графіка та поверни відповідь ВИКЛЮЧНО у форматі валідного JSON без markdown-обгорток (без ```json).
    Всі текстові поля пиши {lang_str}.

    Структура JSON:
    {{
        "direction": "BUY" або "SELL" або "PAUSE" (став PAUSE, якщо на графіку вузький боковик/флет або немає чіткого сигналу),
        "win_prob": ціле число від 50 до 92 (ймовірність успіху),
        "entry": "Поточна ціна (якщо видно на осі праворуч, інакше 'За ринком')",
        "fvg_status": "Бичачий FVG ▲" або "Ведмежий FVG ▼" або "Немає FVG" (переклади на потрібну мову),
        "brk_status": "Пробій опору ▲" або "Пробій підтримки ▼" або "У каналі" (переклади на потрібну мову),
        "pat_status": "Відкуп / Поглинання ▲" або "Відбій / Поглинання ▼" або "Без патерну" (переклади на потрібну мову),
        "bull_power": ціле число від 15 до 85 (сила покупців у відсотках),
        "reasons": [
            "Коротке пояснення 1 (тренд / структура ринку)",
            "Коротке пояснення 2 (рівні підтримки/опору або FVG)",
            "Коротке пояснення 3 (останні свічки / патерни / індикатори)"
        ]
    }}
    """

    image = Image.open(io.BytesIO(image_bytes))
    response = gemini_client.models.generate_content(
        model="gemini-2.5-flash",
        contents=,
        config=genai_types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.2
        )
    )
    return json.loads(response.text)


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

            reasons_text = "\n".join([f"• {r}" for r in res.get("reasons", [])])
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
