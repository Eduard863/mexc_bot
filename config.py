# -*- coding: utf-8 -*-
"""
config.py — загрузка .env, дефолтные настройки бота и эндпоинтов.
RU-first (EN in parentheses).

Требуемые переменные в .env:
- MEXC_API_KEY
- MEXC_API_SECRET
- TG_TOKEN
- TG_CHAT_ID

Жёсткие правила из памяти:
- Только альткоины (ALT only) — BTC и «топовые» монеты по умолчанию исключены.
- Telegram — только через https://api.telegram.org (никаких IP/override).
- Допуск по задержке (latency/clock skew) ≤ 2–3 сек, иначе ⚠️.

"""

from __future__ import annotations
import os
import socket
from dataclasses import dataclass, field
from typing import Set, List

from dotenv import load_dotenv


# ---------- Популярные/топ монеты, которые исключаем по умолчанию ----------
# Uppercase tickers без суффиксов. Список можно дополнять.
_TOP_COINS: Set[str] = {
    "BTC", "ETH", "SOL", "XRP", "BNB", "ADA", "DOGE", "TRX", "TON", "LTC",
    "DOT", "BCH", "AVAX", "LINK", "MATIC", "SHIB", "NEAR", "UNI", "ATOM",
    "XLM", "ETC", "APT", "ICP", "FIL", "HBAR", "ARB", "OP", "SUI", "TIA",
    "PEPE", "WIF"
}


# ---------- Дефолтные настройки логики бота ----------
@dataclass(frozen=True)
class Defaults:
    """
    Дефолты из вашей «памяти» (as requested):
    - Интервал анализа импульсов = 3 сек (default_interval_sec)
    - Мин. объём импульса = 1200 USDT (min_impulse_usdt)
    - Стены учитывать 🟢 (consider_walls)
    - TP = 0.3% (tp_pct), SL = 0.1% (sl_pct)
    - Фильтры перевеса объёмов:
        • Логика 1 (микроимпульсы): 60/40 = 1.5x (vol_ratio_logic1)
        • Логика 2 (продолжение):   70/30 = 2.0x (vol_ratio_logic2)
mexc_ws_private.py    - Закрытие по умолчанию:
        • Логика 1: фиксированный TP (close_mode_logic1="tp")
        • Логика 2: по импульсу/трейлинг (close_mode_logic2="impulse")
    - Допуск задержки времени = 3 сек (max_skew_sec)
    """
    default_interval_sec: int = 3
    min_impulse_usdt: float = 1200.0
    consider_walls: bool = True
    tp_pct: float = 0.003   # 0.3%
    sl_pct: float = 0.001   # 0.1%

    vol_ratio_logic1: float = 1.5
    vol_ratio_logic2: float = 2.0

    close_mode_logic1: str = "tp"       # "tp" | "impulse"
    close_mode_logic2: str = "impulse"  # "tp" | "impulse"

    # уведомления об объёмах импульсов по умолчанию (on/off)
    impulse_notify_enabled: bool = True

    # максимум допустимой рассинхронизации времени (UTC vs локальное)
    max_skew_sec: int = 3


# ---------- Эндпоинты и константы интеграций ----------
@dataclass(frozen=True)
class Endpoints:
    """
    Базовые URL-адреса (можно переопределить через ENV).
    Для частных WS обычно требуется авторизация (логин-фрейм) или listenKey.
    """
    # Telegram — строго домен, как вы требовали
    telegram_base: str = "https://api.telegram.org"

    # MEXC REST (контракты USDT-M)
    mexc_contract_rest: str = field(default="https://contract.mexc.com", repr=False)

    # MEXC WS (public/private) — по умолчанию единая точка, логин внутри приватного коннекта
    mexc_contract_ws_public: str = field(default="wss://contract.mexc.com/ws", repr=False)
    mexc_contract_ws_private: str = field(default="wss://contract.mexc.com/ws", repr=False)

    # (Опционально) Spot WS, если когда-нибудь понадобится публичная лента спота
    mexc_spot_ws_public: str = field(default="wss://wbs.mexc.com/raw/ws", repr=False)


# ---------- Конфиг приложения ----------
@dataclass
class AppConfig:
    mexc_api_key: str
    mexc_api_secret: str
    tg_token: str
    tg_chat_id: str

    endpoints: Endpoints = field(default_factory=Endpoints)
    defaults: Defaults = field(default_factory=Defaults)

    # Список исключённых монет (топы) — по умолчанию включает BTC и популярные
    blacklist: Set[str] = field(default_factory=lambda: set(_TOP_COINS))

    # Жёсткое правило: глобально выключаем BTC
    exclude_btc: bool = True

    # Разрешённый суффикс торговых пар на MEXC (контракты USDT-M)
    # На MEXC фьючи обычно "SYMBOL_USDT". Держим это явно.
    usdt_suffix: str = "_USDT"

    def is_symbol_allowed(self, symbol: str) -> bool:
        """
        Разрешаем только ALT-символы, не входящие в чёрный список топов.
        symbol может приходить как "ada_usdt", "ADA_USDT", "ADAUSDT".
        """
        sym_up = normalize_symbol(symbol)
        base = base_asset(sym_up, self.usdt_suffix)

        if self.exclude_btc and base == "BTC":
            return False
        if base in self.blacklist:
            return False
        # Допускаем только пары к USDT для фьючей
        return sym_up.endswith(self.usdt_suffix)

    def filter_allowed(self, symbols: List[str]) -> List[str]:
        """Отфильтровать список символов до допустимых ALT."""
        out: List[str] = []
        for s in symbols:
            sym = normalize_symbol(s)
            if self.is_symbol_allowed(sym):
                out.append(sym)
        return out


# ---------- Вспомогательные утилиты символов ----------
def normalize_symbol(symbol: str) -> str:
    """
    Приводим к виду UPPERCASE с подчёркиванием: "ADA_USDT".
    Приходит может быть "adausdt" или "ada_usdt" — нормализуем.
    """
    s = symbol.strip().upper()
    if s.endswith("USDT") and not s.endswith("_USDT"):
        # например "ADAUSDT" -> "ADA_USDT"
        base = s[:-4]
        return f"{base}_USDT"
    return s


def base_asset(symbol_up: str, usdt_suffix: str) -> str:
    """Вернуть базовый тикер без суффикса, напр. 'ADA_USDT' -> 'ADA'."""
    if symbol_up.endswith(usdt_suffix):
        return symbol_up[: -len(usdt_suffix)]
    return symbol_up


# ---------- Загрузка .env и построение AppConfig ----------
class ConfigError(RuntimeError):
    pass


def _env(name: str) -> str:
    v = os.getenv(name)
    if not v:
        raise ConfigError(f"Отсутствует обязательная переменная окружения: {name}")
    return v


def detect_runtime_host_label() -> str:
    """
    Вернуть строку для отчётов:
    - Если Termux/Android → 'Телефон'
    - Иначе → 'VPS: <hostname>'
    """
    # Простая эвристика Termux/Android
    if os.getenv("TERMUX_VERSION") or os.getenv("ANDROID_DATA"):
        return "Телефон"
    host = socket.gethostname() or "unknown"
    return f"VPS: {host}"


def load_config() -> AppConfig:
    """Загрузить конфиг из .env и собрать AppConfig."""
    load_dotenv(override=True)

    cfg = AppConfig(
        mexc_api_key=_env("MEXC_API_KEY"),
        mexc_api_secret=_env("MEXC_API_SECRET"),
        tg_token=_env("TG_TOKEN"),
        tg_chat_id=_env("TG_CHAT_ID"),
    )

    # Позволим переопределить URL-ы через ENV при необходимости (без DNS-хака)
    mexc_rest = os.getenv("MEXC_CONTRACT_REST")
    mexc_pub_ws = os.getenv("MEXC_CONTRACT_WS_PUBLIC")
    mexc_prv_ws = os.getenv("MEXC_CONTRACT_WS_PRIVATE")
    mexc_spot_ws = os.getenv("MEXC_SPOT_WS_PUBLIC")

    ep = cfg.endpoints
    object.__setattr__(ep, "telegram_base", "https://api.telegram.org")  # фиксируем правило

    if mexc_rest:
        object.__setattr__(ep, "mexc_contract_rest", mexc_rest)
    if mexc_pub_ws:
        object.__setattr__(ep, "mexc_contract_ws_public", mexc_pub_ws)
    if mexc_prv_ws:
        object.__setattr__(ep, "mexc_contract_ws_private", mexc_prv_ws)
    if mexc_spot_ws:
        object.__setattr__(ep, "mexc_spot_ws_public", mexc_spot_ws)

    return cfg
