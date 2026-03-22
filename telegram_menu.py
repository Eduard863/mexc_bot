# -*- coding: utf-8 -*-
"""
telegram_menu.py — Telegram-дашборд трейдера.
- автообновление каждые 3 сек
- настройки по каждой монете: логика, сумма сделки, реинвест, плечо
"""

import asyncio
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

import state
from config import load_config
from utils import HeartbeatMonitor

cfg = load_config()
heartbeat = HeartbeatMonitor()

dashboard_message_id = None
dashboard_chat_id = None


# ---------- ДАШБОРД ----------
def build_dashboard_text() -> str:
    """Собрать текст дашборда по данным из state.py"""
    lines = ["📊 Дашборд трейдера\n"]

    # баланс
    bal = state.get_balance()
    lines.append(f"Баланс: 💰 {bal.own:.2f} USDT | 🎁 {bal.bonus:.2f} USDT\n")

    # лампы статуса
    lamps = heartbeat.summary_lamps()
    lines.append(f"Public WS: {lamps['public_ws']} | Private WS: {lamps['private_ws']} | TG: {lamps['telegram']}\n")

    # монеты
    trade_settings = state.get_all_trade_settings()
    if not trade_settings:
        lines.append("Монеты не добавлены")
    else:
        for symbol, settings in trade_settings.items():
            logic = settings.get("logic")
            amount = settings.get("amount_usdt", 0)
            reinvest = settings.get("reinvest", True)
            leverage = settings.get("leverage", 100)
            max_leverage = settings.get("max_leverage", 100)

            logic_txt = "❌ выкл."
            if logic == 1:
                logic_txt = "Логика 1"
            elif logic == 2:
                logic_txt = "Логика 2"

            reinv_txt = "♻️ ON" if reinvest else "♻️ OFF"

            lines.append(
                f"{symbol}: {logic_txt} | 💵 {amount} USDT | {reinv_txt} | 🪙 x{leverage} (max {max_leverage})"
            )

    return "\n".join(lines)


def build_dashboard_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⚙️ Монеты", callback_data="coins")],
        [InlineKeyboardButton("🔄 Обновить", callback_data="refresh")]
    ])


# ---------- ОБРАБОТЧИКИ ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка команды /start"""
    global dashboard_message_id, dashboard_chat_id
    text = build_dashboard_text()
    msg = await update.message.reply_text(text, reply_markup=build_dashboard_keyboard())
    dashboard_message_id = msg.message_id
    dashboard_chat_id = msg.chat_id
    asyncio.create_task(auto_update_dashboard(context))


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка кнопок"""
    query = update.callback_query
    await query.answer()

    if query.data == "refresh":
        await query.edit_message_text(
            text=build_dashboard_text(),
            reply_markup=build_dashboard_keyboard()
        )
    elif query.data == "coins":
        await query.edit_message_text(
            "Монеты для торговли:",
            reply_markup=build_coin_list_menu()
        )
    elif query.data.startswith("coin_"):
        symbol = query.data.split("_", 1)[1]
        await query.edit_message_text(
            text=f"⚙️ Настройки {symbol}",
            reply_markup=build_coin_settings_menu(symbol)
        )


async def auto_update_dashboard(context: ContextTypes.DEFAULT_TYPE):
    """Автообновление дашборда каждые 3 сек"""
    global dashboard_message_id, dashboard_chat_id
    while True:
        await asyncio.sleep(3)
        if dashboard_chat_id and dashboard_message_id:
            try:
                await context.bot.edit_message_text(
                    chat_id=dashboard_chat_id,
                    message_id=dashboard_message_id,
                    text=build_dashboard_text(),
                    reply_markup=build_dashboard_keyboard()
                )
            except Exception:
                pass


# ---------- ИНИЦИАЛИЗАЦИЯ ----------
def init_telegram_app() -> Application:
    app = Application.builder().token(cfg.tg_token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    return app
