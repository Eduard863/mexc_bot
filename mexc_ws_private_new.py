# -*- coding: utf-8 -*-
"""
mexc_ws_private.py — подключение к приватному WebSocket для баланса и позиций.
"""

import asyncio
import json
import time
import hmac
import hashlib
import websockets
import logging

import state
from config import load_config
from utils import HeartbeatMonitor

cfg = load_config()
log = logging.getLogger("mexc.private")
heartbeat = HeartbeatMonitor()


# ---------- подпись для авторизации ----------
def make_signature(api_key: str, api_secret: str) -> dict:
    ts = int(time.time() * 1000)
    msg = str(ts) + api_key
    signature = hmac.new(api_secret.encode(), msg.encode(), hashlib.sha256).hexdigest()
    return {
        "method": "login",
        "apiKey": api_key,
        "reqTime": ts,
        "signature": signature,
    }


# ---------- обработка сообщений ----------
async def handle_message(msg: dict) -> None:
    channel = msg.get("channel", "")
    data = msg.get("data", {})

    # Баланс
    if channel == "push.personal.asset":
        assets = data.get("balances", [])
        for a in assets:
            if a.get("currency") == "USDT":
                own = float(a.get("availableBalance", 0))
                bonus = float(a.get("bonusBalance", 0))
                state.update_balance(own, bonus)
                log.info(f"💰 Баланс обновлен: own={own}, bonus={bonus}")

    # Позиции
    elif channel == "push.personal.position":
        positions = data if isinstance(data, list) else []
        for p in positions:
            pos = {
                "symbol": p.get("symbol"),
                "side": p.get("positionSide"),
                "leverage": p.get("leverage", 0),
                "entry_price": float(p.get("avgEntryPrice", 0)),
                "pos_vol": float(p.get("positionVolume", 0)),
                "unrealized_pnl": float(p.get("unrealizedPnl", 0)),
            }
            state.update_position(pos)
        log.info("📌 Позиции обновлены")


# ---------- основной цикл ----------
async def run_private_ws():
    url = cfg.endpoints.mexc_contract_ws_private
    api_key = cfg.mexc_api_key
    api_secret = cfg.mexc_api_secret

    while True:
        try:
            async with websockets.connect(url, ping_interval=20, ping_timeout=20) as ws:
                log.info("🔑 Подключение к Private WS")
                heartbeat.update("private_ws")

                # Авторизация
                login_msg = make_signature(api_key, api_secret)
                await ws.send(json.dumps(login_msg))
                log.info("Отправлен логин")

                # Подписки на баланс и позиции
                await ws.send(json.dumps({
                    "method": "sub.personal.asset",
                    "params": {}
                }))
                await ws.send(json.dumps({
                    "method": "sub.personal.position",
                    "params": {}
                }))

                # Слушаем сообщения
                async for message in ws:
                    heartbeat.update("private_ws")
                    msg = json.loads(message)
                    await handle_message(msg)

        except Exception as e:
            log.error(f"❌ Ошибка private WS: {e}")
            await asyncio.sleep(5)
