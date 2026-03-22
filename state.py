# -*- coding: utf-8 -*-
"""
state.py — общее хранилище данных для бота.
Хранит:
- баланс (свои и бонусы),
- позиции,
- стены ордербука,
- импульсы,
- торговые настройки монет (логика + сумма + реинвест + плечо + макс. плечо),
- управление монетами (добавить, отключить, удалить, список).
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Optional, List
import threading


# ---------- БАЛАНС ----------
@dataclass
class Balance:
    own: float = 0.0     # 💰 Свои USDT
    bonus: float = 0.0   # 🎁 Бонусы USDT

    def total(self) -> float:
        return self.own + self.bonus


_balance = Balance()
_balance_lock = threading.Lock()


def update_balance(own: float, bonus: float) -> None:
    global _balance
    with _balance_lock:
        _balance.own = own
        _balance.bonus = bonus


def get_balance() -> Balance:
    with _balance_lock:
        return Balance(_balance.own, _balance.bonus)


# ---------- ПОЗИЦИИ ----------
@dataclass
class Position:
    symbol: str
    side: str          # "long" / "short"
    leverage: int
    entry_price: float
    amount: float
    unrealized_pnl: float = 0.0


_positions: Dict[str, Position] = {}
_positions_lock = threading.Lock()


def update_position(pos: Position) -> None:
    with _positions_lock:
        _positions[pos.symbol] = pos


def remove_position(symbol: str) -> None:
    with _positions_lock:
        _positions.pop(symbol, None)


def get_positions() -> List[Position]:
    with _positions_lock:
        return list(_positions.values())


# ---------- СТЕНЫ ОРДЕРБУКА ----------
@dataclass
class Wall:
    price: float
    volume: float
    eaten_pct: float
    broken: bool       # True = пробита ✅, False = удерживается ❌


@dataclass
class OrderbookWalls:
    support: Optional[Wall] = None
    resistance: Optional[Wall] = None


_walls: Dict[str, OrderbookWalls] = {}
_walls_lock = threading.Lock()


def update_walls(symbol: str, support: Optional[Wall], resistance: Optional[Wall]) -> None:
    with _walls_lock:
        _walls[symbol] = OrderbookWalls(support, resistance)


def get_walls(symbol: str) -> OrderbookWalls:
    with _walls_lock:
        return _walls.get(symbol, OrderbookWalls())


# ---------- ИМПУЛЬСЫ ----------
@dataclass
class ImpulseVolumes:
    buy_volume: float = 0.0
    sell_volume: float = 0.0
    signal: Optional[str] = None   # "long" / "short" / None


_impulses: Dict[str, ImpulseVolumes] = {}
_impulse_lock = threading.Lock()


def update_impulse(symbol: str, buy_volume: float, sell_volume: float, signal: Optional[str]) -> None:
    with _impulse_lock:
        _impulses[symbol] = ImpulseVolumes(buy_volume, sell_volume, signal)


def get_impulse(symbol: str) -> ImpulseVolumes:
    with _impulse_lock:
        return _impulses.get(symbol, ImpulseVolumes())


# ---------- ТОРГОВЫЕ НАСТРОЙКИ ПО МОНЕТАМ ----------
_trade_settings: Dict[str, Dict[str, Optional[float]]] = {}
_trade_lock = threading.Lock()


def add_coin(symbol: str, logic: Optional[int] = None, amount: float = 0,
             reinvest: bool = True, leverage: int = 100, max_leverage: int = 100) -> None:
    """
    Добавить монету в список (если уже есть — обновятся параметры).
    logic: 1 (Логика 1), 2 (Логика 2), None (выключена)
    amount: сумма сделки в USDT
    reinvest: True (реинвест включён) / False (выключен)
    leverage: текущее плечо (по умолчанию x100)
    max_leverage: макс. плечо для этой монеты (с MEXC)
    """
    with _trade_lock:
        _trade_settings[symbol] = {
            "logic": logic,
            "amount_usdt": amount,
            "reinvest": reinvest,
            "leverage": leverage,
            "max_leverage": max_leverage
        }


def set_trade_logic(symbol: str, logic: Optional[int]) -> None:
    """Установить логику торговли для монеты (1, 2 или None=выкл)."""
    with _trade_lock:
        if symbol not in _trade_settings:
            _trade_settings[symbol] = {
                "logic": None, "amount_usdt": 0, "reinvest": True,
                "leverage": 100, "max_leverage": 100
            }
        _trade_settings[symbol]["logic"] = logic


def set_trade_amount(symbol: str, amount: float) -> None:
    """Установить сумму сделки для монеты (USDT)."""
    with _trade_lock:
        if symbol not in _trade_settings:
            _trade_settings[symbol] = {
                "logic": None, "amount_usdt": 0, "reinvest": True,
                "leverage": 100, "max_leverage": 100
            }
        _trade_settings[symbol]["amount_usdt"] = amount


def toggle_reinvest(symbol: str) -> None:
    """Переключить режим реинвеста (вкл/выкл)."""
    with _trade_lock:
        if symbol in _trade_settings:
            current = _trade_settings[symbol].get("reinvest", True)
            _trade_settings[symbol]["reinvest"] = not current


def set_leverage(symbol: str, leverage: int) -> None:
    """Установить текущее плечо для монеты."""
    with _trade_lock:
        if symbol not in _trade_settings:
            _trade_settings[symbol] = {
                "logic": None, "amount_usdt": 0, "reinvest": True,
                "leverage": leverage, "max_leverage": leverage
            }
        _trade_settings[symbol]["leverage"] = leverage


def set_max_leverage(symbol: str, max_leverage: int) -> None:
    """Установить макс. плечо для монеты (обычно с биржи MEXC)."""
    with _trade_lock:
        if symbol in _trade_settings:
            _trade_settings[symbol]["max_leverage"] = max_leverage


def get_trade_settings(symbol: str) -> Dict[str, Optional[float]]:
    """Вернуть настройки по конкретной монете."""
    with _trade_lock:
        return _trade_settings.get(symbol, {
            "logic": None,
            "amount_usdt": 0,
            "reinvest": True,
            "leverage": 100,
            "max_leverage": 100
        })


def get_all_trade_settings() -> Dict[str, Dict[str, Optional[float]]]:
    """Вернуть все настройки по всем монетам."""
    with _trade_lock:
        return dict(_trade_settings)


# ---------- УПРАВЛЕНИЕ МОНЕТАМИ ----------
def disable_coin(symbol: str) -> None:
    """Отключить монету (останется в списке, но не торгуется)."""
    with _trade_lock:
        if symbol in _trade_settings:
            _trade_settings[symbol]["logic"] = None


def remove_coin(symbol: str) -> None:
    """Удалить монету полностью из списка (нужно будет добавить заново)."""
    with _trade_lock:
        _trade_settings.pop(symbol, None)


def list_coins() -> Dict[str, Dict[str, Optional[float]]]:
    """Получить список всех добавленных монет с их настройками."""
    with _trade_lock:
        return dict(_trade_settings)
