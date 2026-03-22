# -*- coding: utf-8 -*-
"""
trading_logic.py — торговая логика (Логика 1 и Логика 2).
После каждой сделки:
- если reinvest=True → новая сумма = старая + PnL,
- если reinvest=False → сумма фиксированная, не меняется.
"""

import state
from datetime import datetime


# ---------- ОБНОВЛЕНИЕ СУММЫ ----------
def update_amount_after_trade(symbol: str, pnl: float) -> None:
    """Обновить сумму сделки после закрытия позиции с учётом реинвеста."""
    settings = state.get_trade_settings(symbol)
    old_amount = settings["amount_usdt"]
    reinvest = settings.get("reinvest", True)

    if reinvest:
        new_amount = max(0, old_amount + pnl)  # растёт или уменьшается
    else:
        new_amount = old_amount  # фиксированная сумма

    state.set_trade_amount(symbol, new_amount)

    print(f"[{datetime.utcnow().strftime('%H:%M:%S')}] "
          f"{symbol} | Закрытие сделки | PnL={pnl:+.2f} USDT | "
          f"Было={old_amount:.2f} → Стало={new_amount:.2f} "
          f"| Реинвест={'ON' if reinvest else 'OFF'}")


# ---------- ЛОГИКА 1 ----------
def logic1_check_entry(buy_vol: float, sell_vol: float, min_vol: float, ratio: float = 1.5) -> str | None:
    """
    Проверка входа по Логике 1 (микроимпульсы).
    Условие: перевес ≥ 60/40 (1.5x) и объём > min_vol.
    Возвращает "long"/"short"/None.
    """
    if buy_vol > sell_vol * ratio and buy_vol > min_vol:
        return "long"
    elif sell_vol > buy_vol * ratio and sell_vol > min_vol:
        return "short"
    return None


def logic1_close_trade(symbol: str, entry_price: float, exit_price: float, direction: str) -> None:
    """
    Закрытие сделки по Логике 1.
    TP = +0.3%, SL = -0.1%, либо выход по рынку при сломе импульса.
    """
    amount = state.get_trade_settings(symbol)["amount_usdt"]
    pnl = (exit_price - entry_price) * amount if direction == "long" else (entry_price - exit_price) * amount
    update_amount_after_trade(symbol, pnl)


# ---------- ЛОГИКА 2 ----------
def logic2_check_entry(buy_vol: float, sell_vol: float, min_vol: float, ratio: float = 2.0) -> str | None:
    """
    Проверка входа по Логике 2 (с продолжением).
    Условие: перевес ≥ 70/30 (2x) и объём > min_vol.
    Возвращает "long"/"short"/None.
    """
    if buy_vol > sell_vol * ratio and buy_vol > min_vol:
        return "long"
    elif sell_vol > buy_vol * ratio and sell_vol > min_vol:
        return "short"
    return None


def logic2_close_trade(symbol: str, entry_price: float, exit_price: float, direction: str) -> None:
    """
    Закрытие сделки по Логике 2.
    Выход: по трейлинг-стопу или при окончании импульса.
    """
    amount = state.get_trade_settings(symbol)["amount_usdt"]
    pnl = (exit_price - entry_price) * amount if direction == "long" else (entry_price - exit_price) * amount
    update_amount_after_trade(symbol, pnl)
