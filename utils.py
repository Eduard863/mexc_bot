# -*- coding: utf-8 -*-
"""
utils.py — общие утилиты: логирование, время, форматирование,
heartbeat (лампы 🟢/⚠️/🔴), отчётные строки с разницей времени,
работа с символами, числами.

Следует требованиям:
- Порог допустимой задержки 2–3 сек (по умолчанию 3 сек).
- Лампы статусов для Public/Private WS и Telegram.
- Отчёты: Биржевое время (UTC), Моё время, Разница со знаком ✅/⚠️.
"""

from __future__ import annotations
import os
import time
import math
import socket
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple

# ---------- ЛОГИ ----------
def configure_logging(level: int = logging.INFO) -> None:
    """
    Настройка логов: компактный формат в stdout.
    """
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%H:%M:%S"
    )


# ---------- ВРЕМЯ И ФОРМАТЫ ----------
def utc_now() -> datetime:
    """Текущее время в UTC (aware)."""
    return datetime.now(timezone.utc)


def local_now() -> datetime:
    """Текущее локальное время (aware, на основе системной зоны)."""
    # В 3.11 лучшая практика — fromtimestamp с tzinfo
    return datetime.fromtimestamp(time.time()).astimezone()


def fmt_hms(dt: datetime) -> str:
    """Формат hh:mm:ss."""
    return dt.strftime("%H:%M:%S")


def fmt_pct(value: float, digits: int = 2) -> str:
    """Формат процента: 0.003 -> '0.30%'."""
    return f"{value * 100:.{digits}f}%"


def fmt_usdt(value: float, digits: int = 2) -> str:
    """Формат денег в USDT."""
    q = f"{value:.{digits}f}"
    return f"{q} USDT"


def fmt_price(value: float, digits: int = 6) -> str:
    """Формат цены с гибкой точностью."""
    if value == 0 or math.isnan(value) or math.isinf(value):
        return str(value)
    # Упростим: если цена < 1 — больше знаков
    if value < 1:
        return f"{value:.{max(digits, 6)}f}".rstrip("0").rstrip(".")
    return f"{value:.{min(digits, 6)}f}".rstrip("0").rstrip(".")


def seconds_between(a: datetime, b: datetime) -> float:
    """Абс. разница во времени в секундах."""
    return abs((a - b).total_seconds())


def time_diff_label(exchange_utc_dt: datetime, max_ok_skew_sec: int = 3) -> Tuple[str, float, str]:
    """
    Формирует строку разницы времени для отчёта:
    Возвращает: (label, diff_sec, emoji)
    label пример: 'Разница: 2.1 сек ✅'
    """
    now_local = local_now()
    diff = seconds_between(now_local.astimezone(timezone.utc), exchange_utc_dt)
    emoji = "✅" if diff <= max_ok_skew_sec else "⚠️"
    label = f"Разница: {diff:.1f} сек {emoji}"
    return label, diff, emoji


def build_time_report(exchange_utc_dt: Optional[datetime], max_ok_skew_sec: int = 3) -> str:
    """
    Готовая многострочная строка отчёта времени:
    • Биржевое время (UTC): hh:mm:ss
    • Моё время: hh:mm:ss
    • Разница: X сек (✅/⚠️)
    """
    now_local_dt = local_now()
    parts = []
    if exchange_utc_dt is None:
        # Если биржевое время неизвестно — всё равно покажем локальное
        parts.append(f"• Биржевое время (UTC): неизвестно")
    else:
        parts.append(f"• Биржевое время (UTC): {fmt_hms(exchange_utc_dt)}")

    parts.append(f"• Моё время: {fmt_hms(now_local_dt)}")

    if exchange_utc_dt is not None:
        diff_label, _, _ = time_diff_label(exchange_utc_dt, max_ok_skew_sec)
        parts.append(f"• {diff_label}")
    else:
        parts.append("• Разница: н/д")

    return "\n".join(parts)


# ---------- СЕРВЕР/ХОСТ ----------
def runtime_host_label() -> str:
    """
    'Телефон' для Termux/Android, иначе 'VPS: <hostname>'.
    """
    if os.getenv("TERMUX_VERSION") or os.getenv("ANDROID_DATA"):
        return "Телефон"
    host = socket.gethostname() or "unknown"
    return f"VPS: {host}"


# ---------- HEARTBEAT / ЛАМПЫ ----------
@dataclass
class HeartbeatMonitor:
    """
    Отслеживание «подписи соединения» (heartbeat/ping).
    Храним время последнего успешного сигнала для каждого канала.
    Правила:
    - <= ok_threshold_sec  → 🟢
    - <= warn_threshold_sec → ⚠️
    - >  warn_threshold_sec → 🔴
    По умолчанию порог ок = 3 сек (как вы требовали).
    """
    ok_threshold_sec: float = 3.0
    warn_threshold_sec: float = 15.0

    # имя -> монотоник-секунды последнего пинга
    _last: Dict[str, float] = field(default_factory=dict)

    def update(self, name: str) -> None:
        """Зафиксировать «пульс» (успешный ping/pong/ответ)."""
        self._last[name] = time.monotonic()

    def age(self, name: str) -> Optional[float]:
        """Сколько секунд прошло с последнего пинга."""
        t = self._last.get(name)
        if t is None:
            return None
        return max(0.0, time.monotonic() - t)

    def status(self, name: str) -> Tuple[str, str, Optional[float]]:
        """
        Вернуть (emoji, text, age).
        emoji: 🟢 / ⚠️ / 🔴
        text: 'OK' / 'WARN' / 'DEAD'
        age:  секунды с последнего пинга (None если никогда не было)
        """
        a = self.age(name)
        if a is None:
            return "🔴", "DEAD", None
        if a <= self.ok_threshold_sec:
            return "🟢", "OK", a
        if a <= self.warn_threshold_sec:
            return "⚠️", "WARN", a
        return "🔴", "DEAD", a

    def summary_lamps(self) -> Dict[str, str]:
        """
        Удобное краткое резюме для меню Телеграм:
        {'public_ws': '🟢', 'private_ws': '⚠️', 'telegram': '🟢'}
        """
        out: Dict[str, str] = {}
        for key in ("public_ws", "private_ws", "telegram"):
            emoji, _, _ = self.status(key)
            out[key] = emoji
        return out


# ---------- СИМВОЛЫ / ЧИСЛА ----------
def to_symbol_upper(symbol: str) -> str:
    """'ada_usdt' -> 'ADA_USDT'; 'ADAUSDT' -> 'ADA_USDT'."""
    s = symbol.strip().upper()
    if s.endswith("USDT") and not s.endswith("_USDT"):
        return f"{s[:-4]}_USDT"
    return s


def base_asset(symbol_up: str) -> str:
    """'ADA_USDT' -> 'ADA'."""
    if symbol_up.endswith("_USDT"):
        return symbol_up[:-5]
    return symbol_up


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def safe_div(a: float, b: float, fallback: float = 0.0) -> float:
    if b == 0:
        return fallback
    return a / b


# ---------- ОТЧЁТЫ ПО СДЕЛКАМ (общие куски форматирования) ----------
def assemble_trade_header(opening: bool, leverage: Optional[float]) -> str:
    """
    Заголовок сделки с иконкой:
    - Открытие: 🚀
    - Закрытие: 📌
    + плечо (x100) если есть.
    """
    icon = "🚀" if opening else "📌"
    lev = f" x{int(leverage)}" if leverage and leverage > 0 else ""
    return f"{icon} Сделка{lev}"


def assemble_footer_runtime() -> str:
    """Строка с типом среды (Телефон / VPS: host)."""
    return runtime_host_label()
