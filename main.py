# -*- coding: utf-8 -*-
"""
main.py — главный запуск бота
Запускает:
- Telegram-бота (дашборд и меню)
- Private WS (баланс и позиции)
- Public WS (импульсы и стены для монет)
- Мониторинг лампочек в консоли
"""

import asyncio
import logging

from telegram_menu import init_telegram_app
from mexc_ws_private import run_private_ws
from mexc_ws_public import run_public_ws
from utils import HeartbeatMonitor
import state

heartbeat = HeartbeatMonitor()


async def monitor_lamps():
    """Вывод статуса соединений в консоль каждые 5 сек"""
    while True:
        lamps = heartbeat.summary_lamps()
        print(f"[LAMPS] Public WS: {lamps['public_ws']} | "
              f"Private WS: {lamps['private_ws']} | TG: {lamps['telegram']}")
        await asyncio.sleep(5)


async def run_all():
    """Запускаем все компоненты бота"""

    # --- Telegram ---
    tg_app = init_telegram_app()
    await tg_app.initialize()
    await tg_app.start()
    logging.info("✅ Telegram-бот запущен. Напишите /start в чате с ботом.")

    # --- Private WS ---
    asyncio.create_task(run_private_ws())

    # --- Public WS ---
    while True:
        coins = state.list_coins().keys()
        if coins:
            for symbol in coins:
                asyncio.create_task(run_public_ws(symbol))
            break
        else:
            await asyncio.sleep(5)

    # --- Лампочки в консоли ---
    asyncio.create_task(monitor_lamps())

    # --- держим основной цикл живым ---
    try:
        while True:
            await asyncio.sleep(60)
    finally:
        await tg_app.stop()
        await tg_app.shutdown()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%H:%M:%S"
    )
    asyncio.run(run_all())
