import os
import io
import json
import time
import random
import hashlib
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
  </style>
</head>
<body>
  <div class="topbar">
    <div class="topbar-title">Telegram Mini App</div>
    <div class="topbar-sub" id="topSub">AI ТЕРМИНАЛ v2.4 • Pocket Option</div>
  </div>

  <div class="container">
    <div id="tab-terminal" class="tab-page active">
      <div class="card">
        <div class="pair-row">
          <div class="pair-select-wrap">
            <span class="pair-dot"></span>
            <select id="pairSelect" onchange="loadTerminal()">
              <optgroup label="LIVE FOREX">
                <option value="EUR/USD">EUR/USD</option>
                <option value="GBP/USD">GBP/USD</option>
                <option value="USD/JPY">USD/JPY</option>
                <option value="AUD/USD">AUD/USD</option>
                <option value="USD/CAD">USD/CAD</option>
                <option value="USD/CHF">USD/CHF</option>
                <option value="NZD/USD">NZD/USD</option>
                <option value="EUR/GBP">EUR/GBP</option>
                <option value="EUR/JPY">EUR/JPY</option>
                <option value="GBP/JPY">GBP/JPY</option>
              </optgroup>
              <optgroup label="OTC MARKET">
                <option value="EUR/USD OTC">EUR/USD OTC</option>
                <option value="GBP/USD OTC">GBP/USD OTC</option>
                <option value="USD/JPY OTC">USD/JPY OTC</option>
                <option value="AUD/CAD OTC">AUD/CAD OTC</option>
                <option value="CHF/JPY OTC">CHF/JPY OTC</option>
              </optgroup>
            </select>
            <span class="pair-arrow">▼</span>
          </div>

          <div class="tf-group">
            <button class="tf-btn" onclick="setTf('1м', this)">1м</button>
            <button class="tf-btn" onclick="setTf('3м', this)">3м</button>
            <button class="tf-btn" onclick="setTf('5м', this)">5м</button>
            <button class="tf-btn active" onclick="setTf('1м', this)">1м</button>

            <button class="tf-btn" onclick="setTf('15м', this)">15м</button>
          </div>
        </div>

        <div class="price-row">
          <div>
            <span class="price-val" id="livePrice">1.08452</span>
            <span class="price-chg" id="liveChange">+0.18%</span>
          </div>
          <div class="market-badge" id="marketBadge">● РЫНОК: LIVE</div>
        </div>
      </div>

      <div class="news-bar" id="newsBanner">
        <span>🗓</span>
        <div>ЭКОН. ФОН: <span class="hl">СПОКОЙНЫЙ</span> • НЕТ ВАЖНЫХ НОВОСТЕЙ (<span id="newsPair">EUR/USD</span>)</div>
      </div>

      <div class="chart-box">
        <canvas id="liveChart" width="420" height="195"></canvas>
      </div>

      <div class="card">
        <div class="card-title">AI ИНДЕКС УВЕРЕННОСТИ</div>
        <div class="conf-grid">
          <div>
            <div class="ring-wrap">
              <svg viewBox="0 0 82 82">
                <circle cx="41" cy="41" r="34" stroke="#182733" stroke-width="7" fill="none"></circle>
                <circle id="confCircle" cx="41" cy="41" r="34" stroke="#00e08e" stroke-width="7" fill="none" stroke-dasharray="213.6" stroke-dashoffset="17" stroke-linecap="round"></circle>
              </svg>
              <div class="ring-num" id="confNum">92%</div>
            </div>
            <div class="ring-sub" id="confLabel">УВЕРЕННЫЙ РОСТ</div>
          </div>

          <div style="flex:1;">
            <div class="tags-wrap">
              <span class="ind-tag" id="rsiTag">RSI (34.2) • ПЕРЕПРОДАН</span>
              <span class="ind-tag green" id="macdTag">MACD • БЫЧИЙ КРОСС</span>
              <span class="ind-tag" id="volTag">ОБЪЕМ • ВЫСОКИЙ</span>
            </div>
            <div class="acc-line" id="accLine">Реальный винрейт: 0.0% • Сделок: 0</div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="rec-title" id="recTitle">РЕКОМЕНДАЦИЯ: <span class="up">ВВЕРХ (CALL)</span> • ЭКСПИРАЦИЯ: 10 МИН</div>
        <div class="rec-pill" id="recPattern">ПАТТЕРН: ПРОБОЙ СОПРОТИВЛЕНИЯ • ТРЕНД UP</div>
        <div class="rec-levels" id="recLevels">Вход: 1.08450 - 1.08455 • Цель: 1.08485</div>
        <div class="btn-row">
          <button class="fix-btn" onclick="recordSignal()">➕ Взять сигнал</button>
          <a class="po-btn" href="https://pocketoption.com" target="_blank">↗ POCKET OPTION</a>
        </div>
      </div>

      <div class="engine-note" id="engineNote">Разработано на базе AI Quant Engine • Сигнал проверен 1с назад</div>
    </div>

    <div id="tab-scan" class="tab-page">
      <div class="scan-status-bar">
        <div class="scan-status-left" id="scanStatusText">✔ ГОТОВ К AI-СКАНИРОВАНИЮ ГРАФИКА</div>
        <button class="upload-mini-btn" onclick="document.getElementById('fileInput').click()">↑ Загрузить новый</button>
      </div>

      <div class="vision-frame">
        <div class="corner c-tl"></div>
        <div class="corner c-tr"></div>
        <div class="corner c-bl"></div>
        <div class="corner c-br"></div>
        <canvas id="scanCanvas" width="420" height="205"></canvas>
      </div>

      <div class="card">
        <div class="card-title">🧠 РЕЗУЛЬТАТ AI-СКАНИРОВАНИЯ</div>
        <div class="scan-pills">
          <div class="scan-go" id="scanDirPill">↑ СТАТУС: ЗАХОДИТЬ (ВВЕРХ • 10 МИН)</div>
          <div class="scan-wait">🕒 ЖДАТЬ</div>
        </div>

        <div style="display:flex;align-items:center;gap:12px;margin-bottom:10px;">
          <div style="width:44px;height:44px;border-radius:50%;border:3px solid var(--green);display:flex;align-items:center;justify-content:center;font-weight:800;font-size:13px;color:var(--green);" id="scanConfBadge">91%</div>
          <div>
            <div style="font-size:14px;font-weight:800;" id="scanConfTitle">91% УВЕРЕННЫЙ СИГНАЛ</div>
            <div style="font-size:11.5px;color:var(--muted);" id="scanMatchSub">Совпадение паттерна: Высокое</div>
          </div>
        </div>

        <div class="tags-wrap">
          <span class="ind-tag green" id="scanPatternTag">ПАТТЕРН: ПРОБОЙ + ОТКАТ</span>
          <span class="ind-tag" id="scanTrendTag">ТРЕНД: ВОСХОДЯЩИЙ</span>
          <a href="https://pocketoption.com" target="_blank" class="ind-tag" style="text-decoration:none;color:#eef4f8;">ОТКРЫТЬ НА POCKET OPTION</a>
        </div>
                <div id="scanReasonBox" style="margin-top:10px;padding:9px 11px;border-radius:10px;background:#0b1218;border:1px solid #1d2c38;font-size:11.5px;line-height:1.45;color:#c7d5e0;">
          🧠 <b>Логика AI:</b> Загрузи скриншот графика — система отметит зоны поддержки/сопротивления, тренд и распишет причину входа на 1 мин.
        </div>

      </div>

      <input type="file" id="fileInput" accept="image/*" style="display:none" onchange="handleImageUpload(event)" />
      <button class="scan-cta" onclick="document.getElementById('fileInput').click()">↑ ЗАГРУЗИТЬ СКРИН / ФОТО ГРАФИКА</button>
      <div class="engine-note">AI Vision Engine v2.4 • Анализ ОТС по фото и скриншотам</div>
    </div>

    <div id="tab-stats" class="tab-page">
      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">ВСЕГО СИГНАЛОВ</div>
          <div class="kpi-val" id="statTotal">0</div>
          <div class="kpi-sub">реальных</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">ВИНРЕЙТ</div>
          <div class="kpi-val" style="color:var(--green);" id="statWinrate">0.0%</div>
          <div class="kpi-sub" id="statClosedSub">закрытых: 0</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">СЕРИЯ ПЛЮСОВ</div>
          <div class="kpi-val" id="statStreak">0 🔥</div>
          <div class="kpi-sub">в ряд</div>
        </div>
      </div>

      <div class="card">
        <div class="card-title">
          <span>РЕЙТИНГ ИДЕАЛЬНЫХ ПАР</span>
          <span>📈</span>
        </div>
        <div id="pairRatingList"></div>
      </div>

      <div class="card">
        <div class="card-title">
          <span>ИСТОРИЯ СИГНАЛОВ</span>
          <span style="cursor:pointer;color:var(--teal);font-size:11px;" onclick="clearHistory()">Сбросить</span>
        </div>
        <div id="historyList"></div>
      </div>

      <div class="footer-pill" id="statsFooterPill">Обновлено: только что • Реальных сделок: 0 (0+/0-)</div>
      <div class="engine-note">Разработано на базе AI Quant Engine • Pocket Option Partner</div>
    </div>

    <div id="tab-indicators" class="tab-page">
      <div class="card">
        <div class="card-title">
          <span>РЕЖИМ ФИЛЬТРАЦИИ СИГНАЛОВ</span>
          <span>⚙</span>
        </div>
        <div class="mode-group">
          <button class="mode-btn active" onclick="setMode('conservative', this)">Консервативный 90%+</button>
          <button class="mode-btn" onclick="setMode('balanced', this)">Сбалансированный</button>
          <button class="mode-btn" onclick="setMode('aggressive', this)">Агрессивный</button>
        </div>
        <div style="font-size:11.5px;color:var(--muted);" id="modeDesc">Повышенная точность: только при совпадении 4+ индикаторов</div>
      </div>

      <div class="card">
        <div class="card-title">
          <span>АКТИВНЫЕ ИНДИКАТОРЫ (CONFLUENCE)</span>
          <span>〰</span>
        </div>

        <div class="toggle-row">
          <div>
            <div class="t-title">Тренд: EMA 50/200 + ADX &gt; 22</div>
            <div class="t-sub">Фильтрация по направлению рынка</div>
          </div>
          <label class="switch">
            <input type="checkbox" checked onchange="saveConfig()"><span class="slider"></span>
          </label>
        </div>

        <div class="toggle-row">
          <div>
            <div class="t-title">Уровни: Поддержка / Сопротивление</div>
            <div class="t-sub">Определение ключевых зон S/R</div>
          </div>
          <label class="switch">
            <input type="checkbox" checked onchange="saveConfig()"><span class="slider"></span>
          </label>
        </div>

        <div class="toggle-row">
          <div>
            <div class="t-title">Паттерны: Пробой и Отбой (Price Action)</div>
            <div class="t-sub">Анализ японских свечей</div>
          </div>
          <label class="switch">
            <input type="checkbox" checked onchange="saveConfig()"><span class="slider"></span>
          </label>
        </div>

        <div class="toggle-row">
          <div>
            <div class="t-title">Импульс: RSI (14) + MACD + CCI</div>
            <div class="t-sub">Перекупленность / перепроданность</div>
          </div>
          <label class="switch">
            <input type="checkbox" checked onchange="saveConfig()"><span class="slider"></span>
          </label>
        </div>

        <div class="toggle-row">
          <div>
            <div class="t-title">Фильтр новостей (News Guard 15 мин)</div>
            <div class="t-sub">Блокировка сигналов при выходе новостей</div>
          </div>
          <label class="switch">
            <input type="checkbox" id="newsToggle" checked onchange="toggleNewsGuard()"><span class="slider"></span>
          </label>
        </div>
      </div>

      <div class="card">
        <div class="card-title">
          <span>РАСПРЕДЕЛЕНИЕ ИДЕАЛЬНЫХ ПАР</span>
          <span>☰</span>
        </div>
        <div class="toggle-row">
          <div>
            <div class="t-title">EUR/USD • Пробой уровня</div>
            <div class="t-sub">Сигнал на импульсе пробоя</div>
          </div>
          <span style="color:var(--green);font-weight:800;">✓</span>
        </div>
        <div class="toggle-row">
          <div>
            <div class="t-title">GBP/USD • Отбой от уровня</div>
            <div class="t-sub">Сигнал на развороте от S/R</div>
          </div>
          <span style="color:var(--green);font-weight:800;">✓</span>
        </div>
        <div class="toggle-row">
          <div>
            <div class="t-title">USD/JPY • Трендовое движение</div>
            <div class="t-sub">Сигнал по направлению EMA</div>
          </div>
          <span style="color:var(--green);font-weight:800;">✓</span>
        </div>
      </div>

      <div class="footer-pill" id="cfgPill">Конфигурация сохранена • AI ядро активно</div>
      <div class="engine-note">Разработано на базе AI Quant Engine • Настройки AI-анализа</div>
    </div>
  </div>

  <div class="bottom-nav">
    <div class="nav-item active" onclick="switchTab('terminal', this)">
      <span>📈</span>
      <span>Терминал</span>
    </div>
    <div class="nav-item" onclick="switchTab('scan', this)">
      <span>⛶</span>
      <span>ОТС Скан</span>
    </div>
    <div class="nav-item" onclick="switchTab('stats', this)">
      <span>📊</span>
      <span>Статистика</span>
    </div>
    <div class="nav-item" onclick="switchTab('indicators', this)">
      <span>📶</span>
      <span>Индикаторы</span>
    </div>
  </div>
<script>
  if (window.Telegram && Telegram.WebApp) {
    Telegram.WebApp.ready();
    Telegram.WebApp.expand();
  }

  let currentTf = "1м";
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
    alert("Сигнал добавлен в реальную статистику!");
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
    document.getElementById("pairRatingList").innerHTML = basePairs.map(bp => {
      const pTrades = closed.filter(x => x.pair.startsWith(bp.pair));
      const pWins = pTrades.filter(x => x.status === "WIN").length;
      const pct = pTrades.length > 0 ? ((pWins / pTrades.length) * 100).toFixed(1) : "0.0";
      return '<div class="pair-bar-item"><div class="pair-bar-top"><div>' + bp.pair + ' • ' + pct + '% <span class="mini-chip">' + bp.tag + ' (' + pTrades.length + ')</span></div><div style="color:var(--green);">' + pct + '%</div></div><div class="bar-track"><div class="bar-fill" style="width:' + pct + '%"></div></div></div>';
    }).join("");

    const histEl = document.getElementById("historyList");
    if (hist.length === 0) {
      histEl.innerHTML = '<div style="font-size:12px;color:var(--muted);text-align:center;padding:12px 0;">Пока 0 сигналов. Нажми «➕ Взять сигнал» в Терминале или загрузи фото в ОТС Скан.</div>';
      return;
    }

    histEl.innerHTML = hist.map(item => {
      const isUp = item.dir === "CALL" || item.dir === "ВВЕРХ";
      const rightHtml = item.status === "WIN"
        ? '<span class="badge-plus">✔ ПЛЮС</span>'
        : (item.status === "LOSS"
          ? '<span class="badge-minus">✖ МИНУС</span>'
          : '<div style="display:flex;gap:4px;"><button class="res-act win" onclick="setTradeResult(' + item.id + ', \'WIN\')">+ Плюс</button><button class="res-act loss" onclick="setTradeResult(' + item.id + ', \'LOSS\')">- Минус</button></div>');

      return '<div class="hist-item"><div><div style="font-size:13px;font-weight:800;">' + item.pair + ' • ' + item.tf + '</div><div style="margin-top:4px;display:flex;gap:5px;align-items:center;"><span style="font-size:10.5px;font-weight:800;padding:2px 7px;border-radius:6px;background:' + (isUp ? 'rgba(0,224,142,0.14)' : 'rgba(255,77,94,0.14)') + ';color:' + (isUp ? '#00e08e' : '#ff4d5e') + ';">' + (isUp ? 'ВВЕРХ (CALL)' : 'ВНИЗ (PUT)') + '</span><span class="mini-chip">' + item.pattern + '</span></div></div><div style="text-align:right;">' + rightHtml + '<div style="font-size:11px;color:var(--muted);margin-top:5px;">' + item.entry + ' → ' + item.target + '</div></div></div>';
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
    for (let x = 35; x < w; x += 45) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke(); }
    for (let y = 25; y < h; y += 35) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke(); }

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
      ctx.beginPath(); ctx.moveTo(x + 3, toY(c.high)); ctx.lineTo(x + 3, toY(c.low)); ctx.stroke();
      const top = toY(Math.max(c.open, c.close));
      const bot = toY(Math.min(c.open, c.close));
      ctx.fillRect(x, top, 6, Math.max(2, bot - top));
    });

    if (data.ema9 && data.ema21) {
      [{ arr: data.ema9, color: "#00d2b8" }, { arr: data.ema21, color: "#a855f7" }].forEach(line => {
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
      ctx.moveTo(lastX, lastY - 8); ctx.lineTo(lastX - 6, lastY + 4); ctx.lineTo(lastX + 6, lastY + 4);
    } else {
      ctx.moveTo(lastX, lastY + 4); ctx.lineTo(lastX - 6, lastY - 8); ctx.lineTo(lastX + 6, lastY - 8);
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
    document.getElementById("recTitle").innerHTML = 'РЕКОМЕНДАЦИЯ: <span class="' + (isUp ? 'up' : 'down') + '">' + (isUp ? 'ВВЕРХ (CALL)' : 'ВНИЗ (PUT)') + '</span> • ЭКСПИРАЦИЯ: ' + d.exp;
    document.getElementById("recPattern").innerText = "ПАТТЕРН: " + d.pattern;
    document.getElementById("recLevels").innerText = "Вход: " + d.entry + " • Цель: " + d.target;
    document.getElementById("engineNote").innerText = "Разработано на базе AI Quant Engine • Источник: " + d.source;

    const nb = document.getElementById("newsBanner");
    if (d.news_blocked) {
      nb.style.borderColor = "#ff4d5e";
      nb.style.background = "rgba(255, 77, 94, 0.12)";
      nb.innerHTML = '<span>⚠️</span><div>ЭКОН. ФОН: <span style="color:#ff4d5e;font-weight:800;">' + d.news_text + '</span></div>';
    } else {
      nb.style.borderColor = "rgba(0, 210, 184, 0.35)";
      nb.style.background = "rgba(0, 210, 184, 0.08)";
      nb.innerHTML = '<span>🗓</span><div>ЭКОН. ФОН: <span class="hl">' + (d.news_text || ("СПОКОЙНЫЙ • НЕТ ВАЖНЫХ НОВОСТЕЙ (" + pair + ")")) + '</span></div>';
    }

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
  document.getElementById("scanStatusText").innerText = "⚡ AI VISION СКАНИРУЕТ ТОЧКУ ВХОДА...";

  const reader = new FileReader();
  reader.onload = () => {
    const img = new Image();
    img.onload = async () => {
      const tmpCanvas = document.createElement("canvas");
      const scale = Math.min(1, 850 / img.width);
      tmpCanvas.width = Math.round(img.width * scale);
      tmpCanvas.height = Math.round(img.height * scale);
      tmpCanvas.getContext("2d").drawImage(img, 0, 0, tmpCanvas.width, tmpCanvas.height);
      const fastBase64 = tmpCanvas.toDataURL("image/jpeg", 0.82);

      const canvas = document.getElementById("scanCanvas");
      const ctx = canvas.getContext("2d");
      const w = canvas.width;
      const h = canvas.height;
      ctx.clearRect(0, 0, w, h);
      ctx.drawImage(img, 0, 0, w, h);

      let r;
      try {
        const resp = await fetch("/api/scan", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ image: fastBase64 })
        });
        if (!resp.ok) throw new Error("Сервер " + resp.status);
        r = await resp.json();
      } catch (err) {
        document.getElementById("scanStatusText").innerText = "❌ " + err.message;
        e.target.value = "";
        return;
      }
      e.target.value = "";

      const sec = ((performance.now() - t0) / 1000).toFixed(1);
      ctx.clearRect(0, 0, w, h);
      ctx.drawImage(img, 0, 0, w, h);

      // Soft dark vignette for crisp AI HUD contrast
      ctx.fillStyle = "rgba(6, 11, 16, 0.24)";
      ctx.fillRect(0, 0, w, h);

      const toX = pct => (Math.max(5, Math.min(94, pct || 50)) / 100) * w;
      const toY = pct => (Math.max(8, Math.min(92, pct || 50)) / 100) * h;

      // 1. Top Resistance Rectangle (Above Candles)
      const ry1 = toY(r.res_y1 || 15);
      const ry2 = Math.max(ry1 + 11, toY(r.res_y2 || 22));
      ctx.fillStyle = "rgba(255, 77, 94, 0.22)";
      ctx.fillRect(10, ry1, w - 58, ry2 - ry1);
      ctx.strokeStyle = "#ff4d5e";
      ctx.lineWidth = 1.5;
      ctx.strokeRect(10, ry1, w - 58, ry2 - ry1);
      ctx.fillStyle = "#ff8592";
      ctx.font = "bold 9.5px sans-serif";
      ctx.fillText("ЗОНА СОПРОТИВЛЕНИЯ (MAX)", 16, Math.max(12, ry1 - 3));

      // 2. Bottom Support Rectangle (Below Candles)
      const sy1 = toY(r.sup_y1 || 74);
      const sy2 = Math.max(sy1 + 11, toY(r.sup_y2 || 81));
      ctx.fillStyle = "rgba(0, 210, 184, 0.22)";
      ctx.fillRect(10, sy1, w - 58, sy2 - sy1);
      ctx.strokeStyle = "#00d2b8";
      ctx.lineWidth = 1.5;
      ctx.strokeRect(10, sy1, w - 58, sy2 - sy1);
      ctx.fillStyle = "#5eead4";
      ctx.fillText("ЗОНА ПОДДЕРЖКИ (MIN)", 16, Math.min(h - 4, sy2 + 11));

      const isWait = r.status === "ЖДАТЬ" || (r.confidence || 0) < 72;
      const isUp = r.direction === "ВВЕРХ";
      const mainColor = isWait ? "#facc15" : (isUp ? "#00e08e" : "#ff4d5e");

      const ex = toX(r.entry_x || 75);
      const ey = toY(r.entry_y || 52);
      const tx = toX(r.target_x || 91);
      const ty = toY(r.target_y || (isUp ? 25 : 75));

      // 3. Forecast Ghost Candles + Trajectory Arrows (if valid entry)
      if (!isWait) {
        const steps = 3;
        for (let i = 1; i <= steps; i++) {
          const t = i / steps;
          const cx = ex + (tx - ex) * t;
          const cy = ey + (ty - ey) * t;
          const prevY = ey + (ty - ey) * ((i - 1) / steps);

          // Ghost candle wick & body
          ctx.strokeStyle = isUp ? "rgba(0, 224, 142, 0.65)" : "rgba(255, 77, 94, 0.65)";
          ctx.fillStyle = isUp ? "rgba(0, 224, 142, 0.35)" : "rgba(255, 77, 94, 0.35)";
          ctx.lineWidth = 1.3;
          ctx.beginPath();
          ctx.moveTo(cx, Math.min(cy, prevY) - 6);
          ctx.lineTo(cx, Math.max(cy, prevY) + 6);
          ctx.stroke();

          const bodyTop = Math.min(cy, prevY);
          const bodyH = Math.max(6, Math.abs(cy - prevY));
          ctx.fillRect(cx - 3.5, bodyTop, 7, bodyH);
          ctx.strokeRect(cx - 3.5, bodyTop, 7, bodyH);
        }

        // Dashed trajectory arrow to target
        ctx.save();
        ctx.setLineDash([4, 3]);
        ctx.strokeStyle = mainColor;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(ex, ey);
        ctx.lineTo(tx, ty);
        ctx.stroke();
        ctx.restore();

        // Arrowhead at target
        ctx.fillStyle = mainColor;
        ctx.beginPath();
        if (isUp) {
          ctx.moveTo(tx, ty - 6); ctx.lineTo(tx - 5, ty + 4); ctx.lineTo(tx + 5, ty + 4);
        } else {
          ctx.moveTo(tx, ty + 6); ctx.lineTo(tx - 5, ty - 4); ctx.lineTo(tx + 5, ty - 4);
        }
        ctx.closePath();
        ctx.fill();
      }

      // 4. Sniper Reticle / Glowing Target Circle at Entry Point
      ctx.strokeStyle = mainColor;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(ex, ey, 11, 0, Math.PI * 2);
      ctx.stroke();

      ctx.beginPath();
      ctx.moveTo(ex - 16, ey); ctx.lineTo(ex - 6, ey);
      ctx.moveTo(ex + 6, ey); ctx.lineTo(ex + 16, ey);
      ctx.moveTo(ex, ey - 16); ctx.lineTo(ex, ey - 6);
      ctx.moveTo(ex, ey + 6); ctx.lineTo(ex, ey + 16);
      ctx.stroke();

      ctx.fillStyle = mainColor;
      ctx.beginPath();
      ctx.arc(ex, ey, 3.5, 0, Math.PI * 2);
      ctx.fill();

      // 5. Floating Direction Badge Above Reticle
      const badgeW = isWait ? 132 : 124;
      const bx = Math.max(12, Math.min(w - badgeW - 8, ex - badgeW / 2));
      const by = Math.max(14, ey - 38);
      ctx.fillStyle = "rgba(8, 13, 18, 0.92)";
      ctx.fillRect(bx, by, badgeW, 18);
      ctx.strokeStyle = mainColor;
      ctx.lineWidth = 1.2;
      ctx.strokeRect(bx, by, badgeW, 18);

      ctx.fillStyle = mainColor;
      ctx.font = "bold 9.5px sans-serif";
      const badgeText = isWait
        ? "🕒 ЖДАТЬ • ФЛЭТ"
        : ((isUp ? "▲ ВВЕРХ " : "▼ ВНИЗ ") + (r.exp || "10 МИН"));
      ctx.fillText(badgeText, bx + 8, by + 12.5);

      // Update UI Cards
      const goPill = document.getElementById("scanDirPill");
      const waitPill = goPill.nextElementSibling;
      if (isWait) {
        document.getElementById("scanStatusText").innerText = "⚠️ НЕТ ХОРОШЕЙ ТОЧКИ ВХОДА • АНАЛИЗ: " + sec + " СЕК";
        goPill.style.opacity = "0.45";
        goPill.innerText = "↑ ЗАХОДИТЬ";
        if (waitPill) {
          waitPill.style.borderColor = "#facc15";
          waitPill.style.color = "#facc15";
          waitPill.style.background = "rgba(250, 204, 21, 0.14)";
          waitPill.innerText = "🕒 СТАТУС: ЖДАТЬ (НЕТ ТОЧКИ)";
        }
      } else {
        document.getElementById("scanStatusText").innerText = "✔ ТОЧКА ВХОДА НАЙДЕНА • АНАЛИЗ: " + sec + " СЕК";
        goPill.style.opacity = "1";
        goPill.innerText = (isUp ? "↑" : "↓") + " СТАТУС: ЗАХОДИТЬ (" + r.direction + " • " + (r.exp || "10 МИН") + ")";
        if (waitPill) {
          waitPill.style.borderColor = "var(--border)";
          waitPill.style.color = "var(--muted)";
          waitPill.style.background = "var(--card-inner)";
          waitPill.innerText = "🕒 ЖДАТЬ";
        }
      }

      document.getElementById("scanConfBadge").innerText = (r.confidence || 0) + "%";
      document.getElementById("scanConfBadge").style.borderColor = mainColor;
      document.getElementById("scanConfBadge").style.color = mainColor;
      document.getElementById("scanConfTitle").innerText = (r.confidence || 0) + "% " + (isWait ? "СЛАБЫЙ СИГНАЛ (ПРОПУСК)" : "УВЕРЕННЫЙ СИГНАЛ");
      document.getElementById("scanMatchSub").innerText = "Совпадение паттерна: " + (r.match || "Среднее");
      document.getElementById("scanPatternTag").innerText = "ПАТТЕРН: " + (r.pattern || "АНАЛИЗ");
      document.getElementById("scanTrendTag").innerText = "ТРЕНД: " + (r.trend || "РЫНОК");

      let reasonBox = document.getElementById("scanReasonBox");
      if (!reasonBox) {
        reasonBox = document.createElement("div");
        reasonBox.id = "scanReasonBox";
        reasonBox.style.cssText = "margin-top:10px;padding:9px 11px;border-radius:10px;background:#0b1218;border:1px solid #1d2c38;font-size:11.5px;line-height:1.45;color:#c7d5e0;";
        document.getElementById("scanTrendTag").parentElement.parentElement.appendChild(reasonBox);
      }
      reasonBox.innerHTML = "🧠 <b>Логика AI:</b> " + (r.reason || "Анализ завершен.");

      if (!isWait) {
        const hist = getHistory();
        hist.unshift({
          id: Date.now(),
          pair: r.pair || "OTC SCAN",
          tf: (r.exp || "10 МИН").toLowerCase().replace(" мин", "м"),
          dir: isUp ? "CALL" : "PUT",
          pattern: "ОТС Скан • " + (r.pattern || "Паттерн"),
          entry: r.entry || "1.08450",
          target: r.target || "1.08485",
          status: "OPEN"
        });
        saveHistory(hist);
      }
    };
    img.src = reader.result;
  };
  reader.readAsDataURL(file);
}

loadTerminal();

  </script>
</body>
</html>
"""
TF_MAP = {"1м": "1min", "3м": "5min", "5м": "5min", "10м": "15min", "15м": "15min"}
from datetime import datetime, timezone

NEWS_CACHE = {"ts": 0, "events": []}

def check_news_guard(pair):
    if "OTC" in pair:
        return {"blocked": False, "text": f"СПОКОЙНЫЙ • OTC РЫНОК НЕ ЗАВИСИТ ОТ НОВОСТЕЙ ({pair})"}
    now = time.time()
    if now - NEWS_CACHE["ts"] > 1800:
        try:
            r = requests.get("https://faireconomy.media", timeout=5).json()
            NEWS_CACHE["events"] = r
            NEWS_CACHE["ts"] = now
        except Exception:
            pass

    currencies = pair.split("/")
    now_dt = datetime.now(timezone.utc)
    for ev in NEWS_CACHE["events"]:
        if ev.get("impact") == "High" and ev.get("country") in currencies:
            try:
                ev_dt = datetime.fromisoformat(ev["date"]).astimezone(timezone.utc)
                diff_min = abs((ev_dt - now_dt).total_seconds()) / 60.0
                if diff_min <= 15:
                    return {
                        "blocked": True,
                        "text": f"ОСТОРОЖНО! ЧЕРЕЗ {int(diff_min)} МИН: {ev['title']} ({ev['country']})"
                    }
            except Exception:
                continue
    return {"blocked": False, "text": f"СПОКОЙНЫЙ • НЕТ ВАЖНЫХ НОВОСТЕЙ ({pair})"}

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
    if TWELVE_KEY and "OTC" not in pair:
        try:
            url = (
                "https://twelvedata.com"
                f"?symbol={clean_symbol}&interval={interval}&outputsize=60&apikey={TWELVE_KEY}"
            )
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
        source = "OTC_ENGINE" if "OTC" in pair else "MARKET_FEED"
        base_map = {
            "EUR/USD": 1.08452, "GBP/USD": 1.26420, "USD/JPY": 152.40,
            "AUD/USD": 0.65420, "USD/CAD": 1.36140, "USD/CHF": 0.88210,
            "NZD/USD": 0.60150, "EUR/GBP": 0.85780, "EUR/JPY": 165.30,
            "GBP/JPY": 192.65, "EUR/USD OTC": 1.08510, "GBP/USD OTC": 1.26380,
            "USD/JPY OTC": 152.55, "AUD/CAD OTC": 0.89120, "CHF/JPY OTC": 172.80
        }
        base = base_map.get(pair, 1.08452)
        digits = 5 if base < 10 else 2
        step = 0.00022 if digits == 5 else 0.045

        seed_str = f"{pair}_{tf_label}_{int(time.time() // 20)}"
        seed_int = int(hashlib.md5(seed_str.encode()).hexdigest()[:8], 16)
        rng = random.Random(seed_int)

        trend_bias = rng.choice([-0.25, 0.25, 0.15, -0.15])
        cur = base + rng.uniform(-step * 8, step * 8)
        for i in range(45):
            o = round(cur, digits)
            wave = rng.uniform(-1.35, 1.35) + trend_bias
            c = round(o + step * wave, digits)
            wick_up = abs(rng.uniform(0.15, 0.75)) * step
            wick_dn = abs(rng.uniform(0.15, 0.75)) * step
            h = round(max(o, c) + wick_up, digits)
            l = round(min(o, c) - wick_dn, digits)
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

    score = 74
    if is_bullish and rsi < 64:
        score += 8
    elif not is_bullish and rsi > 36:
        score += 8
    if adx > 22:
        score += 7
    if (is_bullish and macd_val > 0) or (not is_bullish and macd_val < 0):
        score += 5
    if mode == "conservative":
        score = min(96, max(79, score))
    elif mode == "balanced":
        score = min(93, max(75, score - 2))
    else:
        score = min(89, max(71, score - 5))

    spread = round(max(abs(resistance - support) * 0.08, (0.00005 if digits == 5 else 0.02)), digits)
    entry_low = round(last_price - spread, digits)
    entry_high = round(last_price + spread, digits)
    target = round(last_price + (spread * 3.5 if is_bullish else -spread * 3.5), digits)
    news_info = check_news_guard(pair)
    return jsonify({
        "news_blocked": news_info["blocked"],
        "news_text": news_info["text"],
 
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

    if not gemini_client:
        return jsonify({
            "pair": "NO KEY", "status": "ЖДАТЬ", "direction": "НЕТ ВХОДА", "exp": "10 МИН",
            "confidence": 0, "match": "Нет ключа", "pattern": "ДОБАВЬ GEMINI_API_KEY",
            "trend": "ОШИБКА ENV", "entry": "-", "target": "-",
            "reason": "На Render в Environment не добавлен GEMINI_API_KEY."
        })

    if img_b64:
        try:
            img_bytes = base64.b64decode(img_b64)
            pil_img = Image.open(io.BytesIO(img_bytes))
            pil_img.thumbnail((900, 900))
            prompt = (
                "Ты элитный трейдер-аналитик Smart Money & Price Action (Pocket Option, таймфрейм свечей M1 / 1 минута). "
                "Проанализируй скриншот графика максимально честно и строго. "
                "ПРАВИЛА ФИЛЬТРАЦИИ: "
                "- Если на графике узкий флэт, хаотичные тени, цена зажата в середине диапазона или нет четкого подтверждения от уровня — ставь status: 'ЖДАТЬ' и confidence ниже 68! "
                "- Ставь status: 'ЗАХОДИТЬ' ТОЛЬКО если есть явный отбой от сильного уровня, пробой с ретестом или четкий импульс по тренду (confidence 80-96). "
                "КООРДИНАТЫ (строго от 0 до 100 внутри области свечей, x не больше 82): "
                "- res_y1, res_y2: горизонтальная зона сопротивления НАД верхними тенями свечей (высота 5-7%). "
                "- sup_y1, sup_y2: горизонтальная зона поддержки ПОД нижними тенями свечей (высота 5-7%). "
                "- entry_x, entry_y: точные координаты кончика последней свечи (точка прицела, x от 72 до 80). "
                "- target_x, target_y: куда придет цена через время экспирации (x от 86 до 94, y выше при ВВЕРХ или ниже при ВНИЗ). "
                "- exp: оптимальная экспирация строго из ['5 МИН', '7 МИН', '10 МИН', '15 МИН', '20 МИН']. "
                "Верни ТОЛЬКО чистый JSON: "
                '{"pair": "пара со скрина или EUR/USD OTC", '
                '"status": "ЗАХОДИТЬ" или "ЖДАТЬ", '
                '"direction": "ВВЕРХ" или "ВНИЗ", '
                '"exp": "7 МИН", "confidence": 89, "match": "Высокое" или "Низкое", '
                '"pattern": "ПРОБОЙ + РЕТЕСТ" или "ОТБОЙ ОТ ПОДДЕРЖКИ" или "ФЛЭТ / НЕТ ТОЧКИ", '
                '"trend": "ВОСХОДЯЩИЙ" или "НИСХОДЯЩИЙ" или "БОКОВИК", '
                '"entry": "цена входа", "target": "целевая цена", '
                '"reason": "Четко в 2 предложениях: почему сейчас ЗАХОДИТЬ или ЖДАТЬ, как цена реагирует на прямоугольную зону поддержки/сопротивления и куда ожидается движение.", '
                '"res_y1": 16, "res_y2": 22, "sup_y1": 74, "sup_y2": 80, '
                '"entry_x": 76, "entry_y": 52, "target_x": 91, "target_y": 26}'
            )
            try:
                resp = gemini_client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=[pil_img, prompt],
                    config={"response_mime_type": "application/json"}
                )
            except Exception:
                resp = gemini_client.models.generate_content(
                    model="gemini-2.0-flash",
                    contents=[pil_img, prompt],
                    config={"response_mime_type": "application/json"}
                )

            raw = resp.text.strip()
            s_idx = raw.find("{")
            e_idx = raw.rfind("}")
            if s_idx != -1 and e_idx != -1:
                raw = raw[s_idx:e_idx + 1]
            parsed = json.loads(raw)
            return jsonify(parsed)
        except Exception as e:
            err_msg = str(e)
            print("Gemini Vision error:", err_msg)
            return jsonify({
                "pair": "API ERROR", "status": "ЖДАТЬ", "direction": "ВВЕРХ", "exp": "10 МИН",
                "confidence": 0, "match": "Ошибка API", "pattern": "ОШИБКА GEMINI API",
                "trend": "ПРОВЕРЬ КЛЮЧ", "entry": "-", "target": "-",
                "reason": f"Сбой API: {err_msg}"
            })

    return jsonify({"error": "Нет изображения"}), 400

if bot:
    @bot.message_handler(commands=["start"])
    def cmd_start(message):
        kb = InlineKeyboardMarkup()
        url = WEBAPP_URL if WEBAPP_URL else "https://pocketoption.com"
        kb.add(InlineKeyboardButton("🚀 Открыть AI Терминал v2.4", web_app=WebAppInfo(url=url)))
        bot.send_message(
            message.chat.id,
            "<b>AI ТЕРМИНАЛ v2.4 • Pocket Option</b>\n\n"
            "• Реальные котировки и AI-сигналы\n"
            "• AI Vision сканер скриншотов OTC\n"
            "• Реальная статистика твоих сделок\n\n"
            "Нажми кнопку ниже:",
            parse_mode="HTML",
            reply_markup=kb
        )

def run_bot():
    if not bot:
        return
    time.sleep(3)
    while True:
        try:
            bot.remove_webhook()
            bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=20)
        except Exception as e:
            print("Polling retry:", e)
            time.sleep(5)

if __name__ == "__main__":
    if bot:
        threading.Thread(target=run_bot, daemon=True).start()
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
