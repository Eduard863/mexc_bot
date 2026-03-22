# -*- coding: utf-8 -*-
"""
telegram_menu.py — Telegram-дашборд трейдера.
- автообновление каждые 3 сек
- настройки по каждой монете: логика, сумма сделки, реинвест, плечо (с max_leverage)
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

            lines.append(f"{symbol}: {logic_txt} | 💵 {amount} USDT | {reinv_txt} | 🪙 x{leverage} (max {max_leverage})")

    return "\n".join(lines)


def build_dashboard_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⚙️ Монеты", callback_data="coins")],
        [InlineKeyboardButton("🔄 Обновить", callback_data="refresh")]
    ])


# ---------- МЕНЮ НАСТРОЕК ДЛЯ МОНЕТ ----------
def build_coin_settings_menu(symbol: str):
    """Меню настроек для конкретной монеты"""
    settings = state.get_trade_settings(symbol)
    logic = settings.get("logic")
    amount = settings.get("amount_usdt", 0)
    reinvest = settings.get("reinvest", True)
    leverage = settings.get("leverage", 100)
    max_leverage = settings.get("max_leverage", 100)

    logic1 = "✅" if logic == 1 else "❌"
    logic2 = "✅" if logic == 2 else "❌"
    logic_off = "✅" if logic is None else "❌"
    reinvest_txt = "♻️ Реинвест: ✅" if reinvest else "♻️ Реинвест: ❌"

    def amt_btn(val):
        return f"{val}{' ✅' if amount == val else ''}"

    def lev_btn(val):
        return f"x{val}{' ✅' if leverage == val else ''}"

    # строим шкалу плеча динамически по max_leverage
    lev_buttons = []
    step = 25 if max_leverage > 50 else 10
    for v in range(step, max_leverage + 1, step):
        lev_buttons.append(InlineKeyboardButton(lev_btn(v), callback_data=f"lev_{symbol}_{v}"))

    keyboard = [
        [InlineKeyboardButton(f"Логика 1 {logic1}", callback_data=f"logic1_{symbol}")],
        [InlineKeyboardButton(f"Логика 2 {logic2}", callback_data=f"logic2_{symbol}")],
        [InlineKeyboardButton(f"❌ Выкл {logic_off}", callback_data=f"logic0_{symbol}")],
        [
            InlineKeyboardButton(amt_btn(50), callback_data=f"amt_{symbol}_50"),
            InlineKeyboardButton(amt_btn(100), callback_data=f"amt_{symbol}_100"),
        ],
        [
            InlineKeyboardButton(amt_btn(200), callback_data=f"amt_{symbol}_200"),
            InlineKeyboardButton(amt_btn(500), callback_data=f"amt_{symbol}_500"),
        ],
        [InlineKeyboardButton(amt_btn(1000), callback_data=f"amt_{symbol}_1000")],
        [InlineKeyboardButton("✍️ Своя сумма", callback_data=f"amt_{symbol}_custom")],
        [InlineKeyboardButton(reinvest_txt, callback_data=f"reinv_{symbol}")],
        [InlineKeyboardButton(f"🪙 Плечо: x{leverage} (max {max_leverage})", callback_data="noop")],
    ]

    # добавляем кнопки плеча по строкам по 2
    for i in range(0, len(lev_buttons), 2):
        keyboard.append(lev_buttons[i:i+2])

    keyboard.append([InlineKeyboardButton("⬅️ Назад", callback_data="back")])
    return InlineKeyboardMarkup(keyboard)


async def handle_coin_settings(query, symbol: str):
    """Обработка нажатий для монеты"""
    data = query.data

    if data.startswith("logic1_"):
        state.set_trade_logic(symbol, 1)
    elif data.startswith("logic2_"):
        state.set_trade_logic(symbol, 2)
    elif data.startswith("logic0_"):
        state.set_trade_logic(symbol, None)
    elif data.startswith("amt_"):
        parts = data.split("_")
        if parts[-1] == "custom":
            await query.edit_message_text(
                f"Введите сумму USDT для {symbol}:"
            )
            return
        else:
            amount = int(parts[-1])
            state.set_trade_amount(symbol, amount)
    elif data.startswith("reinv_"):
        state.toggle_reinvest(symbol)
    elif data.startswith("lev_"):
        parts = data.split("_")
        lev_val = int(parts[-1])
        state.set_leverage(symbol, lev_val)

    # обновляем меню
    await query.edit_message_text(
        text=f"⚙️ Настройки {symbol}",
        reply_markup=build_coin_settings_menu(symbol)
    )


def build_coin_list_menu():
    """Список монет (для выбора конкретной)"""
    trade_settings = state.get_all_trade_settings()
    keyboard = []

    for symbol in trade_settings.keys():
        keyboard.append([
            InlineKeyboardButton(symbol, callback_data=f"coin_{symbol}")
        ])

    keyboard.append([InlineKeyboardButton("⬅️ Назад", callback_data="back")])
    return InlineKeyboardMarkup(keyboard)


# ---------- ОБРАБОТЧИКИ ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global dashboard_message_id, dashboard_chat_id
    text = build_dashboard_text()
    msg = await update.message.reply_text(text, reply_markup=build_dashboard_keyboard())
    dashboard_message_id = msg.message_id
    dashboard_chat_id = msg.chat_id
    asyncio.create_task(auto_update_dashboard(context))


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
    elif query.data.startswith(("logic1_", "logic2_", "logic0_", "amt_", "reinv_", "lev_")):
        symbol = query.data.split("_", 1)[1]
        await handle_coin_settings(query, symbol)
    elif query.data == "back":
        await query.edit_message_text(
            text=build_dashboard_text(),
            reply_markup=build_dashboard_keyboard()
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
            except Exception as e:
                print("Ошибка автообновления:", e)


def init_telegram_app() -> Application:
    app = Application.builder().token(cfg.tg_token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    return app
