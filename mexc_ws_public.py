# -*- coding: utf-8 -*-
"""
mexc_ws_public.py — публичный WebSocket для импульсов и стен.
"""

import asyncio
import json
import time
import websockets
import logging
from collections import defaultdict

import state
from config import load_config
from utils import HeartbeatMonitor

cfg = load_config()
log = logging.getLogger("mexc.public")
heartbeat = HeartbeatMonitor()

# буфер сделок
_trade_buffer = defaultdict(lambda: {"buy": 0.0, "sell": 0.0})
_last_flush = defaultdict(lambda: time.time())


async def flush_impulse(symbol: str):
    """Каждые N секунд обновляем импульс в state."""
    global _trade_buffer, _last_flush
    interval = cfg.defaults.default_interval_sec
    now = time.time()

    if now - _last_flush[symbol] >= interval:
        buy_vol = _trade_buffer[symbol]["buy"]
        sell_vol = _trade_buffer[symbol]["sell"]

        signal = None
        if buy_vol > cfg.defaults.min_impulse_usdt and buy_vol > sell_vol * cfg.defaults.vol_ratio_logic1:
            signal = "long"
        elif sell_vol > cfg.defaults.min_impulse_usdt and sell_vol > buy_vol * cfg.defaults.vol_ratio_logic1:
            signal = "short"

        state.update_impulse(symbol, buy_vol, sell_vol, signal)
        log.info(f"[{symbol}] Импульс {interval}с: buy={buy_vol:.1f}, sell={sell_vol:.1f}, signal={signal}")

        _trade_buffer[symbol] = {"buy": 0.0, "sell": 0.0}
        _last_flush[symbol] = now


async def handle_message(symbol: str, msg: dict) -> None:
    """Обработка сообщений от WS."""
    channel = msg.get("channel")
    if not channel:
        return

    # ---------- Сделки ----------
    if channel == "push.deal":
        trades = msg.get("data", [])
        for t in trades:
            price = float(t["p"])
            qty = float(t["v"])
            side = t["T"]  # BUY / SELL
            volume = price * qty
            if side == "BUY":
                _trade_buffer[symbol]["buy"] += volume
            else:
                _trade_buffer[symbol]["sell"] += volume

        await flush_impulse(symbol)

    # ---------- Ордербук ----------
    elif channel == "push.depth.full":
        data = msg.get("data", {})
        asks = data.get("asks", [])
        bids = data.get("bids", [])

        best_ask = None
        best_bid = None

        if asks:
            asks_sorted = sorted(asks, key=lambda x: float(x[0]))
            for price, vol in asks_sorted:
                if float(vol) > cfg.defaults.min_impulse_usdt:
                    best_ask = (float(price), float(vol))
                    break
        if bids:
            bids_sorted = sorted(bids, key=lambda x: -float(x[0]))
            for price, vol in bids_sorted:
                if float(vol) > cfg.defaults.min_impulse_usdt:
                    best_bid = (float(price), float(vol))
                    break

        support = None
        resistance = None

        # поддержка
        if best_bid:
            price, vol = best_bid
            prev = state.get_walls(symbol).support
            eaten_pct = 0.0
            broken = False
            if prev and prev.price == price:
                eaten_pct = 100 * (1 - vol / prev.volume) if prev.volume > 0 else 0
                if eaten_pct >= 100:
                    broken = True
            support = state.Wall(price=price, volume=vol, eaten_pct=eaten_pct, broken=broken)

        # сопротивление
        if best_ask:
            price, vol = best_ask
            prev = state.get_walls(symbol).resistance
            eaten_pct = 0.0
            broken = False
            if prev and prev.price == price:
                eaten_pct = 100 * (1 - vol / prev.volume) if prev.volume > 0 else 0
                if eaten_pct >= 100:
                    broken = True
            resistance = state.Wall(price=price, volume=vol, eaten_pct=eaten_pct, broken=broken)

        state.update_walls(symbol, support, resistance)


async def run_public_ws(symbol: str):
    """Запуск публичного WS для монеты."""
    url = cfg.endpoints.mexc_contract_ws_public
    while True:
        try:
            async with websockets.connect(url, ping_interval=20, ping_timeout=20) as ws:
                log.info(f"🌐 Подключено к Public WS для {symbol}")
                heartbeat.update("public_ws")

                # подписка на сделки
                await ws.send(json.dumps({
                    "method": "sub.deal",
                    "params": {"symbol": symbol}
                }))

                # подписка на ордербук
                await ws.send(json.dumps({
                    "method": "sub.depth.full",
                    "params": {"symbol": symbol}
                }))

                async for message in ws:
                    heartbeat.update("public_ws")
                    msg = json.loads(message)
                    await handle_message(symbol, msg)

        except Exception as e:
            log.error(f"Ошибка public WS {symbol}: {e}")
            await asyncio.sleep(5)
