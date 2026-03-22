# -*- coding: utf-8 -*-
"""
mexc_ws_private.py — приватный WebSocket для баланса и позиций.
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


def make_signature(api_key: str, api_secret: str) -> dict:
    """Формируем сообщение для логина в приватный WS."""
    ts = int(time.time() * 1000)
    msg = f"{api_key}{ts}"
    signature = hmac.new(api_secret.encode(), msg.encode(), hashlib.sha256).hexdigest()
    return {
        "method": "login",
        "params": {
            "apiKey": api_key,
            "reqTime": ts,
            "signature": signature
        }
    }


async def handle_message(msg: dict) -> None:
    """Обработка сообщений приватного WS."""
    channel = msg.get("channel")
    if not channel:
        return

    # ---------- Баланс ----------
    if channel == "push.personal.asset":
        data = msg.get("data", {})
        own = 0.0
        bonus = 0.0
        for asset in data.get("balances", []):
            if asset.get("currency") == "USDT":
                own = float(asset.get("availableBalance", 0))
                bonus = float(asset.get("bonusBalance", 0))
        state.update_balance(own, bonus)
        log.info(f"Баланс обновлён: own={own:.2f}, bonus={bonus:.2f}")

    # ---------- Позиции ----------
    elif channel == "push.personal.position":
        for p in msg.get("data", []):
            pos = state.Position(
                symbol=p["symbol"],
                side=p["positionSide"].lower(),  # long / short
                leverage=int(p.get("leverage", 0)),
                entry_price=float(p.get("avgEntryPrice", 0)),
                amount=float(p.get("positionVolume", 0)),
                unrealized_pnl=float(p.get("unrealizedPnl", 0)),
            )
            if pos.amount == 0:
                state.remove_position(pos.symbol)
            else:
                state.update_position(pos)
        log.info("Позиции обновлены")


async def run_private_ws():
    """Запуск приватного WS."""
    url = cfg.endpoints.mexc_contract_ws_private
    api_key = cfg.mexc_api_key
    api_secret = cfg.mexc_api_secret

    while True:
        try:
            async with websockets.connect(url, ping_interval=20, ping_timeout=20) as ws:
                log.info("🔐 Подключено к Private WS")
                heartbeat.update("private_ws")

                # Логин
                login_msg = make_signature(api_key, api_secret)
                await ws.send(json.dumps(login_msg))
                log.info("Отправлен логин")
                resp = await ws.recv()
                log.info(f"Ответ логина от биржи: {resp}")

                # Подписка на баланс
                await ws.send(json.dumps({
                    "method": "sub.personal.asset"}))

                # Подписка на позиции
                await ws.send(json.dumps({
                    "method": "sub.personal.position"}))

                async for message in ws:
                    heartbeat.update("private_ws")
                    msg = json.loads(message)
                    await handle_message(msg)

        except Exception as e:
           log.error(f"Ошибка private WS: {e}")
           log.error(f"URL для подключения: {url}")
           await asyncio.sleep(5)
