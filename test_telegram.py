# -*- coding: utf-8 -*-
"""
test_telegram.py — проверка токена Telegram
"""

import os
import requests
from dotenv import load_dotenv

load_dotenv()

TG_TOKEN = os.getenv("TG_TOKEN")
TG_CHAT_ID = os.getenv("TG_CHAT_ID")

if not TG_TOKEN or not TG_CHAT_ID:
    print("❌ Нет TG_TOKEN или TG_CHAT_ID в .env")
    exit(1)

url = f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage"
payload = {
    "chat_id": TG_CHAT_ID,
    "text": "✅ Тест: бот работает!"
}

resp = requests.post(url, data=payload)
print("HTTP status:", resp.status_code)
print("Response:", resp.text)
