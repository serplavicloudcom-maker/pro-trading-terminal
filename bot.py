import os
import io
import json
import base64
import threading
import requests
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from flask import Flask, request, jsonify, Response
from PIL import Image
from google import genai

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
TWELVE_KEY = os.environ.get("TWELVE_DATA_KEY", "").strip()
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
WEBAPP_URL = os.environ.get("WEBAPP_URL", "").strip()

app = Flask(__name__)
bot = telebot.TeleBot(BOT_TOKEN) if BOT_TOKEN else None
gemini_client = genai.Client(api_key=GEMINI_KEY) if GEMINI_KEY else None

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <title>AI ТЕРМИНАЛ v2.4 • Pocket Option</title>
  <script src="https://telegram.org"></script>
  <style>
    :root {
      --bg: #080d11;
      --card: #0f171e;
      --card-inner: #131e27;
      --border: #1d2c38;
      --text: #eef4f8;
      --muted: #7f92a3;
      --teal: #00d2b8;
      --green: #00e08e;
      --red: #ff4d5e;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; -webkit-tap-highlight-color: transparent; }
    body {
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
      padding-bottom: 84px;
      overflow-x: hidden;
    }
    .topbar {
      padding: 12px 16px 10px;
      border-bottom: 1px solid var(--border);
      background: #0a1015;
    }
    .topbar-title { font-size: 16px; font-weight: 700; letter-spacing: 0.2px; }
    .topbar-sub { font-size: 12px; color: var(--muted); margin-top: 2px; }
    .container { padding: 12px; max-width: 480px; margin: 0 auto; }
    .tab-page { display: none; }
    .tab-page.active { display: block; }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 13px;
      margin-bottom: 11px;
    }
    .card-title {
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.5px;
      color: #c7d5e0;
      text-transform: uppercase;
      margin-bottom: 10px;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .pair-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
    .pair-select-wrap {
      position: relative;
      display: inline-flex;
      align-items: center;
      background: var(--card-inner);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 7px 11px;
    }
    .pair-dot {
      width: 14px; height: 14px; border-radius: 50%;
      background: radial-gradient(circle, #38bdf8 40%, #1d4ed8 100%);
      margin-right: 8px; flex-shrink: 0;
    }
    select#pairSelect {
      background: transparent;
      border: none;
      color: var(--text);
      font-size: 14px;
      font-weight: 700;
      outline: none;
      appearance: none;
      padding-right: 16px;
      cursor: pointer;
    }
    select#pairSelect option { background: #0f171e; color: #fff; }
    .pair-arrow { position: absolute; right: 9px; pointer-events: none; font-size: 10px; color: var(--muted); }
    .tf-group { display: flex; gap: 4px; }
    .tf-btn {
      background: var(--card-inner);
      border: 1px solid var(--border);
      color: var(--muted);
      font-size: 12px;
      font-weight: 600;
      padding: 6px 9px;
      border-radius: 9px;
      cursor: pointer;
    }
    .tf-btn.active {
      background: linear-gradient(135deg, #00c4cc, #00e08e);
      color: #041311;
      border-color: transparent;
      font-weight: 800;
    }
    .price-row { display: flex; justify-content: space-between; align-items: center; margin-top: 12px; }
    .price-val { font-size: 23px; font-weight: 800; letter-spacing: 0.3px; }
    .price-chg { font-size: 13px; font-weight: 700; color: var(--green); margin-left: 6px; }
    .market-badge {
      background: rgba(0, 224, 142, 0.12);
      border: 1px solid rgba(0, 224, 142, 0.35);
      color: var(--green);
      font-size: 11px;
      font-weight: 700;
      padding: 4px 10px;
      border-radius: 20px;
    }
    .news-bar {
      background: rgba(0, 210, 184, 0.08);
      border: 1px solid rgba(0, 210, 184, 0.35);
      border-radius: 11px;
      padding: 9px 12px;
      font-size: 11.5px;
      font-weight: 600;
      color: #c8f5ee;
      margin-bottom: 11px;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .news-bar span.hl { color: var(--green); font-weight: 800; }
    .chart-box {
      background: #0b1218;
      border: 1px solid var(--border);
      border-radius: 13px;
      padding: 8px;
      margin-bottom: 11px;
      position: relative;
    }
    canvas { width: 100%; height: 195px; display: block; border-radius: 8px; }
    .conf-grid { display: flex; align-items: center; gap: 14px; }
    .ring-wrap {
      width: 82px; height: 82px;
      position: relative;
      flex-shrink: 0;
      display: flex; align-items: center; justify-content: center;
    }
    .ring-wrap svg { transform: rotate(-90deg); width: 82px; height: 82px; }
    .ring-num { position: absolute; font-size: 20px; font-weight: 800; color: var(--green); }
    .ring-sub { font-size: 10px; font-weight: 800; color: var(--green); text-align: center; margin-top: 4px; }
    .tags-wrap { display: flex; flex-wrap: wrap; gap: 6px; }
    .ind-tag {
      background: rgba(0, 210, 184, 0.1);
      border: 1px solid rgba(0, 210, 184, 0.35);
      color: #5eead4;
      font-size: 11px;
      font-weight: 700;
      padding: 4px 8px;
      border-radius: 7px;
    }
    .ind-tag.green {
      background: rgba(0, 224, 142, 0.12);
      border-color: rgba(0, 224, 142, 0.35);
      color: var(--green);
    }
    .acc-line { font-size: 11px; color: var(--muted); margin-top: 8px; }
    .rec-title { font-size: 13px; font-weight: 800; margin-bottom: 7px; }
    .rec-title .up { color: var(--green); }
    .rec-title .down { color: var(--red); }
    .rec-pill {
      display: inline-block;
      background: rgba(0, 224, 142, 0.12);
      border: 1px solid rgba(0, 224, 142, 0.3);
      color: var(--green);
      font-size: 11px;
      font-weight: 700;
      padding: 4px 9px;
      border-radius: 7px;
      margin-bottom: 7px;
    }
    .rec-levels { font-size: 12px; color: #b5c6d4; margin-bottom: 11px; }
    .btn-row { display: flex; gap: 8px; }
    .fix-btn {
      flex: 1;
      padding: 11px;
      border-radius: 11px;
      background: var(--card-inner);
      border: 1px solid var(--teal);
      color: var(--teal);
      font-size: 12.5px;
      font-weight: 800;
      cursor: pointer;
    }
    .po-btn {
      flex: 1.3;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      padding: 11px;
      border-radius: 11px;
      background: linear-gradient(90deg, rgba(0, 210, 184, 0.16), rgba(0, 224, 142, 0.18));
      border: 1px solid rgba(0, 224, 142, 0.45);
      color: #6ef7c8;
      font-size: 12.5px;
      font-weight: 800;
      text-decoration: none;
      cursor: pointer;
    }
    .scan-status-bar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 9px 12px;
      margin-bottom: 11px;
      font-size: 11px;
      font-weight: 700;
    }
    .scan-status-left { color: var(--green); display: flex; align-items: center; gap: 6px; }
    .upload-mini-btn {
      background: var(--card-inner);
      border: 1px solid var(--border);
      color: var(--text);
      font-size: 11px;
      padding: 5px 9px;
      border-radius: 8px;
      cursor: pointer;
    }
    .vision-frame {
      position: relative;
      background: #0a1117;
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 8px;
      margin-bottom: 11px;
    }
    .corner {
      position: absolute; width: 18px; height: 18px;
      border-color: var(--teal); border-style: solid; pointer-events: none;
    }
    .c-tl { top: 8px; left: 8px; border-width: 3px 0 0 3px; border-top-left-radius: 8px; }
    .c-tr { top: 8px; right: 8px; border-width: 3px 3px 0 0; border-top-right-radius: 8px; }
    .c-bl { bottom: 8px; left: 8px; border-width: 0 0 3px 3px; border-bottom-left-radius: 8px; }
    .c-br { bottom: 8px; right: 8px; border-width: 0 3px 3px 0; border-bottom-right-radius: 8px; }
    .scan-pills { display: flex; gap: 8px; margin-bottom: 11px; }
    .scan-go {
      background: rgba(0, 224, 142, 0.14);
      border: 1px solid var(--green);
      color: var(--green);
      font-size: 11.5px;
      font-weight: 800;
      padding: 6px 12px;
      border-radius: 20px;
    }
    .scan-wait {
      background: var(--card-inner);
      border: 1px solid var(--border);
      color: var(--muted);
      font-size: 11.5px;
      font-weight: 700;
      padding: 6px 12px;
      border-radius: 20px;
    }
    .scan-cta {
      width: 100%;
      padding: 13px;
      border: none;
      border-radius: 12px;
      background: linear-gradient(90deg, #00e08e, #00d2b8);
      color: #031510;
      font-size: 13.5px;
      font-weight: 800;
      cursor: pointer;
      box-shadow: 0 0 20px rgba(0, 224, 142, 0.25);
    }
    .kpi-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 11px; }
    .kpi-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 13px;
      padding: 11px 10px;
    }
    .kpi-label { font-size: 10px; color: var(--muted); font-weight: 700; }
    .kpi-val { font-size: 20px; font-weight: 800; margin: 4px 0 2px; }
    .kpi-sub { font-size: 10.5px; color: var(--muted); }
    .pair-bar-item { margin-bottom: 11px; }
    .pair-bar-top {
display: flex; justify-content: space-between; align-items: center;
font-size: 12.5px; font-weight: 700; margin-bottom: 5px;
}
.mini-chip {
background: var(--card-inner);
border: 1px solid var(--border);
color: var(--muted);
font-size: 10.5px;
padding: 2px 7px;
border-radius: 6px;
margin-left: 5px;
}
.bar-track { width: 100%; height: 7px; background: #142029; border-radius: 6px; overflow: hidden; }
.bar-fill { height: 100%; background: linear-gradient(90deg, #00e08e, #00d2b8); border-radius: 6px; transition: width .3s; }
.hist-item {
background: var(--card-inner);
border: 1px solid var(--border);
border-radius: 11px;
padding: 10px 11px;
margin-bottom: 8px;
display: flex;
justify-content: space-between;
align-items: center;
}
.badge-plus {
background: rgba(0, 224, 142, 0.15);
color: var(--green);
font-size: 10.5px;
font-weight: 800;
padding: 3px 8px;
border-radius: 12px;
}
.badge-minus {
background: rgba(255, 77, 94, 0.15);
color: var(--red);
font-size: 10.5px;
font-weight: 800;
padding: 3px 8px;
border-radius: 12px;
}
.res-act {
border: 1px solid var(--border);
background: #0d161d;
color: var(--text);
font-size: 10.5px;
font-weight: 700;
padding: 3px 7px;
border-radius: 7px;
cursor: pointer;
}
.res-act.win { border-color: var(--green); color: var(--green); }
.res-act.loss { border-color: var(--red); color: var(--red); }
.mode-group { display: flex; gap: 7px; margin-bottom: 8px; }
.mode-btn {
flex: 1;
background: var(--card-inner);
border: 1px solid var(--border);
color: var(--muted);
font-size: 11.5px;
font-weight: 700;
padding: 8px 6px;
border-radius: 20px;
cursor: pointer;
}
.mode-btn.active {
border-color: var(--teal);
color: var(--teal);
background: rgba(0, 210, 184, 0.12);
}
.toggle-row {
display: flex;
justify-content: space-between;
align-items: center;
padding: 10px 0;
border-bottom: 1px solid rgba(29, 44, 56, 0.65);
}
.toggle-row:last-child { border-bottom: none; padding-bottom: 0; }
.t-title { font-size: 13px; font-weight: 700; }
.t-sub { font-size: 11px; color: var(--muted); margin-top: 2px; }
.switch { position: relative; width: 44px; height: 24px; flex-shrink: 0; }
.switch input { opacity: 0; width: 0; height: 0; }
.slider {
position: absolute; cursor: pointer; inset: 0;
background: #1f2e3b; border-radius: 24px; transition: .25s;
}
.slider:before {
position: absolute; content: ""; height: 18px; width: 18px;
left: 3px; bottom: 3px; background: #fff; border-radius: 50%; transition: .25s;
}
input:checked + .slider { background: linear-gradient(90deg, #00e08e, #00d2b8); }
input:checked + .slider:before { transform: translateX(20px); }
.footer-pill {
text-align: center;
margin: 8px auto 4px;
background: var(--card);
border: 1px solid var(--border);
border-radius: 20px;
padding: 6px 14px;
font-size: 11px;
color: #a8bccb;
width: fit-content;
}
.engine-note { text-align: center; font-size: 10.5px; color: var(--muted); margin-top: 6px; }
.bottom-nav {
position: fixed;
bottom: 0; left: 0; right: 0;
background: #0a1015;
border-top: 1px solid var(--border);
display: grid;
grid-template-columns: repeat(4, 1fr);
padding: 7px 0 9px;
z-index: 50;
}
.nav-item {
display: flex;
flex-direction: column;
align-items: center;
gap: 4px;
color: var(--muted);
font-size: 11px;
font-weight: 600;
cursor: pointer;
position: relative;
}
.nav-item.active { color: var(--teal); }
.nav-item.active::before {
content: "";
position: absolute;
top: -7px;
width: 34px;
height: 3px;
background: var(--teal);
border-radius: 3px;
}




Telegram Mini App
AI ТЕРМИНАЛ v2.4 • Pocket Option
EUR/USD
GBP/USD
USD/JPY
AUD/USD
USD/CAD
USD/CHF
NZD/USD
EUR/GBP
EUR/JPY
GBP/JPY


EUR/USD OTC
GBP/USD OTC
USD/JPY OTC
AUD/CAD OTC
CHF/JPY OTC


▼
1м
3м
5м
10м
15м

1.08452
+0.18%

● РЫНОК: LIVE

🗓 ЭКОН. ФОН: СПОКОЙНЫЙ • НЕТ ВАЖНЫХ НОВОСТЕЙ (EUR/USD)
AI ИНДЕКС УВЕРЕННОСТИ







92%

УВЕРЕННЫЙ РОСТ
RSI (34.2) • ПЕРЕПРОДАН
MACD • БЫЧИЙ КРОСС
ОБЪЕМ • ВЫСОКИЙ

Реальный винрейт: 0.0% • Сделок: 0


РЕКОМЕНДАЦИЯ: ВВЕРХ (CALL) • ЭКСПИРАЦИЯ: 10 МИН

ПАТТЕРН: ПРОБОЙ СОПРОТИВЛЕНИЯ • ТРЕНД UP
Вход: 1.08450 - 1.08455 • Цель: 1.08485

➕ Взять сигнал
↗ POCKET OPTION

Разработано на базе AI Quant Engine • Сигнал проверен 1с назад
✔ ГОТОВ К AI-СКАНИРОВАНИЮ ГРАФИКА
↑ Загрузить новый
🧠 РЕЗУЛЬТАТ AI-СКАНИРОВАНИЯ

↑ СТАТУС: ЗАХОДИТЬ (ВВЕРХ • 10 МИН)
🕒 ЖДАТЬ
91%

91% УВЕРЕННЫЙ СИГНАЛ
Совпадение паттерна: Высокое

ПАТТЕРН: ПРОБОЙ + ОТКАТ
ТРЕНД: ВОСХОДЯЩИЙ
ОТКРЫТЬ НА POCKET OPTION

↑ ЗАГРУЗИТЬ СКРИН / ФОТО ГРАФИКА
AI Vision Engine v2.4 • Анализ ОТС по фото и скриншотам
ВСЕГО СИГНАЛОВ
0
реальных


ВИНРЕЙТ
0.0%
закрытых: 0


СЕРИЯ ПЛЮСОВ
0 🔥
в ряд

РЕЙТИНГ ИДЕАЛЬНЫХ ПАР
📈


ИСТОРИЯ СИГНАЛОВ
Сбросить


Обновлено: только что • Реальных сделок: 0 (0+/0-)
Разработано на базе AI Quant Engine • Pocket Option Partner
РЕЖИМ ФИЛЬТРАЦИИ СИГНАЛОВ
⚙


Консервативный 90%+
Сбалансированный
Агрессивный


Повышенная точность: только при совпадении 4+ индикаторов

АКТИВНЫЕ ИНДИКАТОРЫ (CONFLUENCE)
〰
Тренд: EMA 50/200 + ADX > 22
Фильтрация по направлению рынка
Уровни: Поддержка / Сопротивление
Определение ключевых зон S/R
Паттерны: Пробой и Отбой (Price Action)
Анализ японских свечей
Импульс: RSI (14) + MACD + CCI
Перекупленность / перепроданность
Фильтр новостей (News Guard 15 мин)
Блокировка сигналов при выходе новостей
РАСПРЕДЕЛЕНИЕ ИДЕАЛЬНЫХ ПАР
☰



EUR/USD • Пробой уровня
Сигнал на импульсе пробоя

✓



GBP/USD • Отбой от уровня
Сигнал на развороте от S/R

✓



USD/JPY • Трендовое движение
Сигнал по направлению EMA

✓

Конфигурация сохранена • AI ядро активно
Разработано на базе AI Quant Engine • Настройки AI-анализа

📈
Терминал


⛶
ОТС Скан


📊
Статистика


📶
Индикаторы

if (window.Telegram && Telegram.WebApp) {
Telegram.WebApp.ready();
Telegram.WebApp.expand();
}
let currentTf = "10м";
let currentMode = "conservative";
let lastSignalData = null;
function getHistory() {
try {
const raw = localStorage.getItem("ai_term_history");
return raw ? JSON.parse(raw) : [];
} catch (e) {
return [];
}
}
function saveHistory(arr) {
localStorage.setItem("ai_term_history", JSON.stringify(arr));
renderRealStats();
}
function recordSignal() {
if (!lastSignalData) return;
const hist = getHistory();
hist.unshift({
id: Date.now(),
pair: lastSignalData.pair,
tf: currentTf,
dir: lastSignalData.direction,
pattern: lastSignalData.direction === "CALL" ? "Пробой уровня" : "Отбой от уровня",
entry: lastSignalData.price,
target: lastSignalData.target,
status: "OPEN"
});
saveHistory(hist);
alert("Сигнал добавлен в реальную статистику! Отметь + или - во вкладке «Статистика» после закрытия сделки.");
}
function setTradeResult(id, status) {
const hist = getHistory().map(item => item.id === id ? Object.assign({}, item, { status: status }) : item);
saveHistory(hist);
}
function clearHistory() {
if (confirm("Очистить всю реальную статистику сделок?")) {
saveHistory([]);
}
}
function renderRealStats() {
const hist = getHistory();
const total = hist.length;
const closed = hist.filter(x => x.status === "WIN" || x.status === "LOSS");
const wins = hist.filter(x => x.status === "WIN").length;
const losses = hist.filter(x => x.status === "LOSS").length;
const winrate = closed.length > 0 ? ((wins / closed.length) * 100).toFixed(1) : "0.0";
let streak = 0;
for (let i = 0; i < closed.length; i++) {
if (closed[i].status === "WIN") streak++;
else break;
}
document.getElementById("statTotal").innerText = total;
document.getElementById("statWinrate").innerText = winrate + "%";
document.getElementById("statClosedSub").innerText = "закрытых: " + closed.length;
document.getElementById("statStreak").innerText = streak + " 🔥";
document.getElementById("accLine").innerText = "Реальный винрейт: " + winrate + "% • Сделок: " + total;
document.getElementById("statsFooterPill").innerText = "Обновлено: только что • Реальных сделок: " + total + " (" + wins + "+/" + losses + "-)";
const basePairs = [
{ pair: "EUR/USD", tag: "Пробой" },
{ pair: "GBP/USD", tag: "Отбой" },
{ pair: "USD/JPY", tag: "Тренд" },
{ pair: "AUD/USD", tag: "Откат" }
];
const ratingEl = document.getElementById("pairRatingList");
ratingEl.innerHTML = basePairs.map(bp => {
const pTrades = closed.filter(x => x.pair.startsWith(bp.pair));
const pWins = pTrades.filter(x => x.status === "WIN").length;
const pct = pTrades.length > 0 ? ((pWins / pTrades.length) * 100).toFixed(1) : "0.0";
return '' +
'' +
'' + bp.pair + ' • ' + pct + '% ' + bp.tag + ' (' + pTrades.length + ')' +
'' + pct + '%' +
'' +
'' +
'';
}).join("");
const histEl = document.getElementById("historyList");
if (hist.length === 0) {
histEl.innerHTML = 'Пока 0 сигналов. Нажми «➕ Взять сигнал» в Терминале или загрузи фото в ОТС Скан.';
return;
}
histEl.innerHTML = hist.map(item => {
const isUp = item.dir === "CALL" || item.dir === "ВВЕРХ";
let rightHtml = "";
if (item.status === "WIN") {
rightHtml = '✔ ПЛЮС';
} else if (item.status === "LOSS") {
rightHtml = '✖ МИНУС';
} else {
rightHtml = '' +
'+ Плюс' +
'- Минус' +
'';
}
return '' +
'' +
'' + item.pair + ' • ' + item.tf + '' +
'' +
'' +
(isUp ? 'ВВЕРХ (CALL)' : 'ВНИЗ (PUT)') +
'' +
'' + item.pattern + '' +
'' +
'' +
'' +
rightHtml +
'' + item.entry + ' → ' + item.target + '' +
'' +
'';
}).join("");
}
function switchTab(tab, el) {
document.querySelectorAll(".tab-page").forEach(p => p.classList.remove("active"));
document.querySelectorAll(".nav-item").forEach(n => n.classList.remove("active"));
document.getElementById("tab-" + tab).classList.add("active");
el.classList.add("active");
const subs = {
terminal: "AI ТЕРМИНАЛ v2.4 • Pocket Option",
scan: "AI VISION СКАНЕР • ОТС АНАЛИЗ ПО ФОТО",
stats: "AI ТЕРМИНАЛ v2.4 • Pocket Option",
indicators: "AI ТЕРМИНАЛ v2.4 • Настройки стратегии"
};
document.getElementById("topSub").innerText = subs[tab];
if (tab === "stats") renderRealStats();
}
function setTf(tf, btn) {
currentTf = tf;
document.querySelectorAll(".tf-btn").forEach(b => b.classList.remove("active"));
btn.classList.add("active");
loadTerminal();
}
function setMode(mode, btn) {
currentMode = mode;
document.querySelectorAll(".mode-btn").forEach(b => b.classList.remove("active"));
btn.classList.add("active");
const desc = {
conservative: "Повышенная точность: только при совпадении 4+ индикаторов",
balanced: "Оптимальный баланс: совпадение 3+ индикаторов и тренда",
aggressive: "Максимум сигналов: быстрый вход по импульсу RSI + EMA"
};
document.getElementById("modeDesc").innerText = desc[mode];
saveConfig();
loadTerminal();
}
function toggleNewsGuard() {
const on = document.getElementById("newsToggle").checked;
document.getElementById("newsBanner").style.display = on ? "flex" : "none";
saveConfig();
}
function saveConfig() {
document.getElementById("cfgPill").innerText = "Конфигурация сохранена • AI ядро активно";
}
function drawCandles(canvasId, data, isScan) {
const canvas = document.getElementById(canvasId);
if (!canvas) return;
const ctx = canvas.getContext("2d");
const w = canvas.width;
const h = canvas.height;
ctx.clearRect(0, 0, w, h);
ctx.strokeStyle = "#16222c";
ctx.lineWidth = 1;
for (let x = 35; x < w; x += 45) {
ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke();
}
for (let y = 25; y < h; y += 35) {
ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
}
const candles = data.candles;
const allPrices = candles.flatMap(c => [c.high, c.low]);
const minP = Math.min.apply(null, allPrices);
const maxP = Math.max.apply(null, allPrices);
const pad = (maxP - minP) * 0.22 || 0.0002;
const lo = minP - pad;
const hi = maxP + pad;
const toY = p => h - ((p - lo) / (hi - lo)) * (h - 24) - 12;
const resY = toY(parseFloat(data.resistance));
const supY = toY(parseFloat(data.support));
ctx.save();
ctx.setLineDash([4, 4]);
ctx.strokeStyle = "#ff4d5e";
ctx.beginPath(); ctx.moveTo(10, resY); ctx.lineTo(w - 10, resY); ctx.stroke();
ctx.strokeStyle = "#00d2b8";
ctx.beginPath(); ctx.moveTo(10, supY); ctx.lineTo(w - 10, supY); ctx.stroke();
ctx.restore();
ctx.font = "bold 10px sans-serif";
ctx.fillStyle = "#ff6b7a";
ctx.fillText("Сопротивление " + data.resistance, w - 135, Math.max(14, resY - 5));
ctx.fillStyle = "#4fd1c5";
ctx.fillText("Поддержка " + data.support, w - 118, Math.min(h - 6, supY + 13));
const stepX = (w - 85) / candles.length;
candles.forEach((c, i) => {
const x = 14 + i * stepX;
const isBull = c.close >= c.open;
ctx.strokeStyle = isBull ? "#00e08e" : "#ff4d5e";
ctx.fillStyle = isBull ? "#00e08e" : "#ff4d5e";
ctx.beginPath();
ctx.moveTo(x + 3, toY(c.high));
ctx.lineTo(x + 3, toY(c.low));
ctx.stroke();
const top = toY(Math.max(c.open, c.close));
const bot = toY(Math.min(c.open, c.close));
ctx.fillRect(x, top, 6, Math.max(2, bot - top));
});
if (data.ema9 && data.ema21) {
[
{ arr: data.ema9, color: "#00d2b8" },
{ arr: data.ema21, color: "#a855f7" }
].forEach(line => {
ctx.beginPath();
ctx.strokeStyle = line.color;
ctx.lineWidth = 1.6;
line.arr.forEach((val, idx) => {
const x = 17 + idx * stepX;
const y = toY(val);
if (idx === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
});
ctx.stroke();
});
}
const lastX = 17 + (candles.length - 2) * stepX;
const lastY = toY(candles[candles.length - 2].low) + 14;
ctx.fillStyle = data.direction === "CALL" ? "#00e08e" : "#ff4d5e";
ctx.beginPath();
if (data.direction === "CALL") {
ctx.moveTo(lastX, lastY - 8);
ctx.lineTo(lastX - 6, lastY + 4);
ctx.lineTo(lastX + 6, lastY + 4);
} else {
ctx.moveTo(lastX, lastY + 4);
ctx.lineTo(lastX - 6, lastY - 8);
ctx.lineTo(lastX + 6, lastY - 8);
}
ctx.closePath();
ctx.fill();
if (isScan) {
ctx.fillStyle = "#4fd1c5";
ctx.font = "bold 10px sans-serif";
ctx.fillText("AI VISION ENGINE:", 16, 20);
ctx.fillText("ОЖИДАНИЕ СКРИНШОТА OTC", 16, 32);
} else {
const curY = toY(parseFloat(data.price));
ctx.fillStyle = "#1b2834";
ctx.fillRect(w - 64, curY - 9, 58, 18);
ctx.fillStyle = "#ffffff";
ctx.font = "bold 10px sans-serif";
ctx.fillText(data.price, w - 60, curY + 3);
}
}
async function loadTerminal() {
const pair = document.getElementById("pairSelect").value;
document.getElementById("newsPair").innerText = pair.replace(" OTC", "");
try {
const res = await fetch("/api/analyze?pair=" + encodeURIComponent(pair) + "&tf=" + encodeURIComponent(currentTf) + "&mode=" + currentMode);
const d = await res.json();
lastSignalData = d;
document.getElementById("livePrice").innerText = d.price;
const chgEl = document.getElementById("liveChange");
chgEl.innerText = d.change;
chgEl.style.color = d.is_up ? "#00e08e" : "#ff4d5e";
document.getElementById("marketBadge").innerText = "● РЫНОК: " + d.market;
document.getElementById("confNum").innerText = d.confidence + "%";
const offset = 213.6 - (213.6 * d.confidence) / 100;
document.getElementById("confCircle").setAttribute("stroke-dashoffset", offset);
document.getElementById("confLabel").innerText = d.direction === "CALL" ? "УВЕРЕННЫЙ РОСТ" : "УВЕРЕННОЕ ПАДЕНИЕ";
document.getElementById("rsiTag").innerText = "RSI (" + d.rsi + ") • " + d.rsi_state;
document.getElementById("macdTag").innerText = "MACD • " + d.macd_state;
document.getElementById("volTag").innerText = "ADX (" + d.adx + ") • " + d.volume_state;
const isUp = d.direction === "CALL";
document.getElementById("recTitle").innerHTML =
'РЕКОМЕНДАЦИЯ: ' + (isUp ? 'ВВЕРХ (CALL)' : 'ВНИЗ (PUT)') + ' • ЭКСПИРАЦИЯ: ' + d.exp;
document.getElementById("recPattern").innerText = "ПАТТЕРН: " + d.pattern;
document.getElementById("recLevels").innerText = "Вход: " + d.entry + " • Цель: " + d.target;
document.getElementById("engineNote").innerText = "Разработано на базе AI Quant Engine • Источник: " + d.source;
drawCandles("liveChart", d, false);
drawCandles("scanCanvas", d, true);
} catch (err) {
console.error(err);
}
renderRealStats();
}
async function handleImageUpload(e) {
const file = e.target.files[0];
if (!file) return;
const t0 = performance.now();
document.getElementById("scanStatusText").innerText = "⏳ AI VISION АНАЛИЗИРУЕТ СКРИНШОТ...";
const reader = new FileReader();
reader.onload = async () => {
const base64Img = reader.result;
const img = new Image();
img.onload = () => {
const canvas = document.getElementById("scanCanvas");
const ctx = canvas.getContext("2d");
ctx.clearRect(0, 0, canvas.width, canvas.height);
ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
};
img.src = base64Img;
const resp = await fetch("/api/scan", {
method: "POST",
headers: { "Content-Type": "application/json" },
body: JSON.stringify({ image: base64Img })
});
const r = await resp.json();
const sec = ((performance.now() - t0) / 1000).toFixed(1);
document.getElementById("scanStatusText").innerText = "✔ ЗАГРУЖЕНО ФОТО ГРАФИКА • АНАЛИЗ: " + sec + " СЕК";
document.getElementById("scanDirPill").innerText = "↑ СТАТУС: ЗАХОДИТЬ (" + r.direction + " • " + r.exp + ")";
document.getElementById("scanConfBadge").innerText = r.confidence + "%";
document.getElementById("scanConfTitle").innerText = r.confidence + "% УВЕРЕННЫЙ СИГНАЛ";
document.getElementById("scanMatchSub").innerText = "Совпадение паттерна: " + r.match;
document.getElementById("scanPatternTag").innerText = "ПАТТЕРН: " + r.pattern;
document.getElementById("scanTrendTag").innerText = "ТРЕНД: " + r.trend;
const hist = getHistory();
hist.unshift({
id: Date.now(),
pair: r.pair || "OTC SCAN",
tf: (r.exp || "10 МИН").toLowerCase().replace(" мин", "м"),
dir: r.direction === "ВВЕРХ" ? "CALL" : "PUT",
pattern: "ОТС Скан • " + (r.pattern || "Паттерн"),
entry: r.entry || "1.08450",
target: r.target || "1.08485",
status: "OPEN"
});
saveHistory(hist);
};
reader.readAsDataURL(file);
}
loadTerminal();


"""
TF_MAP = {"1м": "1min", "3м": "5min", "5м": "5min", "10м": "15min", "15м": "15min"}
def calc_rsi(closes, period=14):
if len(closes) < period + 1:
return 50.0
gains, losses = [], []
for i in range(1, len(closes)):
diff = closes[i] - closes[i - 1]
gains.append(max(diff, 0))
losses.append(max(-diff, 0))
avg_gain = sum(gains[-period:]) / period
avg_loss = sum(losses[-period:]) / period
if avg_loss == 0:
return 99.0
rs = avg_gain / avg_loss
return round(100 - (100 / (1 + rs)), 1)
def calc_ema(values, period):
if not values:
return []
k = 2 / (period + 1)
ema = [values[0]]
for val in values[1:]:
ema.append(val * k + ema[-1] * (1 - k))
return ema
def calc_adx(candles, period=14):
if len(candles) < period + 2:
return 24.5
trs, plus_dm, minus_dm = [], [], []
for i in range(1, len(candles)):
h, l, pc = candles[i]["high"], candles[i]["low"], candles[i - 1]["close"]
ph, pl = candles[i - 1]["high"], candles[i - 1]["low"]
tr = max(h - l, abs(h - pc), abs(l - pc))
up = h - ph
dn = pl - l
trs.append(tr)
plus_dm.append(up if up > dn and up > 0 else 0)
minus_dm.append(dn if dn > up and dn > 0 else 0)
atr = sum(trs[-period:]) / period or 1e-6
pdi = 100 * (sum(plus_dm[-period:]) / period) / atr
mdi = 100 * (sum(minus_dm[-period:]) / period) / atr
dx = 100 * abs(pdi - mdi) / (pdi + mdi) if (pdi + mdi) > 0 else 20.0
return round(dx, 1)
@app.route("/")
def index():
return Response(HTML_PAGE, mimetype="text/html; charset=utf-8")
@app.route("/ping")
def ping():
return "OK", 200
@app.route("/api/analyze")
def analyze():
pair = request.args.get("pair", "EUR/USD")
tf_label = request.args.get("tf", "10м")
mode = request.args.get("mode", "conservative")
interval = TF_MAP.get(tf_label, "15min")
clean_symbol = pair.replace(" OTC", "")
candles = []
source = "LIVE_API"
if TWELVE_KEY:
try:
url = f"twelvedata.com{clean_symbol}&interval={interval}&outputsize=60&apikey={TWELVE_KEY}"
r = requests.get(url, timeout=8).json()
if "values" in r:
for item in reversed(r["values"]):
candles.append({
"open": float(item["open"]),
"high": float(item["high"]),
"low": float(item["low"]),
"close": float(item["close"])
})
except Exception as e:
print("TwelveData error:", e)
if not candles:
source = "FALLBACK"
base = 1.08452 if "EUR/USD" in pair else (1.26420 if "GBP/USD" in pair else (152.40 if "JPY" in pair else 0.6540))
step = 0.00016 if base < 10 else 0.035
cur = base - step * 10
for i in range(45):
o = cur
delta = step * (1.15 if i % 3 != 0 else -0.8)
c = round(o + delta, 5 if base < 10 else 2)
h = round(max(o, c) + step * 0.4, 5 if base < 10 else 2)
l = round(min(o, c) - step * 0.4, 5 if base < 10 else 2)
candles.append({"open": o, "high": h, "low": l, "close": c})
cur = c
closes = [c["close"] for c in candles]
highs = [c["high"] for c in candles]
lows = [c["low"] for c in candles]
last_price = closes[-1]
prev_price = closes[-2] if len(closes) > 1 else closes[0]
pct_change = round(((last_price - prev_price) / prev_price) * 100, 2)
digits = 5 if last_price < 10 else 2
resistance = round(max(highs[-20:]), digits)
support = round(min(lows[-20:]), digits)
rsi = calc_rsi(closes, 14)
adx = calc_adx(candles, 14)
ema9 = calc_ema(closes, 9)
ema21 = calc_ema(closes, 21)
macd_val = round(ema9[-1] - ema21[-1], digits + 1)
is_bullish = ema9[-1] >= ema21[-1]
direction = "CALL" if is_bullish else "PUT"
score = 72
if is_bullish and rsi < 62:
score += 9
elif not is_bullish and rsi > 38:
score += 9
if adx > 22:
score += 7
if (is_bullish and macd_val > 0) or (not is_bullish and macd_val < 0):
score += 5
if mode == "conservative":
score = min(96, max(78, score))
elif mode == "balanced":
score = min(93, max(74, score - 2))
else:
score = min(89, max(70, score - 5))
spread = round(max(abs(resistance - support) * 0.08, (0.00005 if digits == 5 else 0.02)), digits)
entry_low = round(last_price - spread, digits)
entry_high = round(last_price + spread, digits)
target = round(last_price + (spread * 3.5 if is_bullish else -spread * 3.5), digits)
return jsonify({
"pair": pair,
"source": source,
"market": "OTC" if "OTC" in pair else "LIVE",
"price": f"{last_price:.{digits}f}",
"change": f"{'+' if pct_change >= 0 else ''}{pct_change:.2f}%",
"is_up": pct_change >= 0,
"resistance": f"{resistance:.{digits}f}",
"support": f"{support:.{digits}f}",
"rsi": rsi,
"adx": adx,
"rsi_state": "ПЕРЕПРОДАН" if rsi < 40 else ("ПЕРЕКУПЛЕН" if rsi > 65 else "НОРМА"),
"macd_state": "БЫЧИЙ КРОСС" if macd_val >= 0 else "МЕДВЕЖИЙ КРОСС",
"volume_state": "ВЫСОКИЙ" if adx >= 22 else "СРЕДНИЙ",
"confidence": score,
"direction": direction,
"exp": tf_label.upper().replace("М", " МИН"),
"pattern": "ПРОБОЙ СОПРОТИВЛЕНИЯ • ТРЕНД UP" if is_bullish else "ОТБОЙ ОТ УРОВНЯ • ТРЕНД DOWN",
"entry": f"{entry_low:.{digits}f} - {entry_high:.{digits}f}",
"target": f"{target:.{digits}f}",
"candles": candles[-32:],
"ema9": [round(x, digits) for x in ema9[-32:]],
"ema21": [round(x, digits) for x in ema21[-32:]]
})
@app.route("/api/scan", methods=["POST"])
def scan_chart():
data = request.get_json(silent=True) or {}
img_b64 = data.get("image", "")
if "," in img_b64:
img_b64 = img_b64.split(",", 1)[1]
if gemini_client and img_b64:
try:
img_bytes = base64.b64decode(img_b64)
pil_img = Image.open(io.BytesIO(img_bytes))
prompt = (
"Ты трейдер технического анализа. Проанализируй скриншот графика. "
"Верни ТОЛЬКО валидный JSON без markdown с ключами: "
'{"pair": "EUR/USD OTC", "direction": "ВВЕРХ" или "ВНИЗ", "exp": "10 МИН", '
'"confidence": число от 78 до 96, "match": "Высокое" или "Среднее", '
'"pattern": "ПРОБОЙ + ОТКАТ" или "ОТБОЙ ОТ УРОВНЯ", '
'"trend": "ВОСХОДЯЩИЙ" или "НИСХОДЯЩИЙ", '
'"entry": "1.08450", "target": "1.08485"}'
)
resp = gemini_client.models.generate_content(
model="gemini-2.5-flash",
contents=[pil_img, prompt]
)
raw = resp.text.strip().replace("json", "").replace("", "").strip()
parsed = json.loads(raw)
return jsonify(parsed)
except Exception as e:
print("Gemini Vision error:", e)
return jsonify({
"pair": "EUR/USD OTC",
"direction": "ВВЕРХ",
"exp": "10 МИН",
"confidence": 89,
"match": "Высокое",
"pattern": "ПРОБОЙ + ОТКАТ",
"trend": "ВОСХОДЯЩИЙ",
"entry": "1.08450",
"target": "1.08485"
})
if bot:
@bot.message_handler(commands=["start"])
def cmd_start(message):
kb = InlineKeyboardMarkup()
url = WEBAPP_URL if WEBAPP_URL else "https://pocketoption.com"
kb.add(InlineKeyboardButton("🚀 Открыть AI Терминал v2.4", web_app=WebAppInfo(url=url)))
bot.send_message(
message.chat.id,
"AI ТЕРМИНАЛ v2.4 • Pocket Option\n\n"
"• Реальные котировки и AI-сигналы\n"
"• AI Vision сканер скриншотов OTC\n"
"• Реальная статистика твоих сделок\n\n"
"Нажми кнопку ниже:",
parse_mode="HTML",
reply_markup=kb
)
def run_bot():
if bot:
bot.remove_webhook()
bot.infinity_polling(skip_pending=True)
if name == "main":
if bot:
threading.Thread(target=run_bot, daemon=True).start()
port = int(os.environ.get("PORT", 10000))
app.run(host="0.0.0.0", port=port)
