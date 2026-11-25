"""Laporan ke grup/chat Telegram (opsional).

Env: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID. Kalau kosong, fungsi ini diam saja.
Setiap pesan diberi 'tanda tangan' agen supaya terasa seperti chat dengan tiap orang.
"""
import os
import time
from pathlib import Path

import requests

AGENT = {"manager": "👔 Raka", "scout": "🔭 Dimas", "writer": "✍️ Sari", "designer": "🎨 Bima",
         "monetizer": "💰 Tari", "publisher": "📲 Yoga", "analyst": "📊 Nadia", "community": "💬 Fajar"}


def _api(method: str, **kw):
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return None
    data = {"chat_id": chat, **kw.pop("data", {})}
    files = kw.pop("files", None)
    for attempt in range(3):  # koneksi ke Telegram kadang putus → coba lagi
        try:
            if files:
                for fh in files.values():
                    fh.seek(0)
            r = requests.post(f"https://api.telegram.org/bot{token}/{method}", data=data, files=files, timeout=90, **kw)
            if not r.ok:
                print(f"[notify] Telegram {method} gagal: {r.status_code} {r.text[:150]}")
            return r
        except Exception as e:
            print(f"[notify] Telegram error (percobaan {attempt + 1}/3): {e}")
            time.sleep(5 * (attempt + 1))
    return None


def say(agent: str, text: str):
    _api("sendMessage", data={"text": f"{AGENT.get(agent, agent)}: {text}"[:4000]})


def album(agent: str, files: list[Path], caption: str):
    """Kirim pratinjau carousel (maks 10 gambar) + caption."""
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token or not files:
        return
    import json
    media, handles = [], {}
    for i, f in enumerate(files[:10]):
        key = f"f{i}"
        handles[key] = open(f, "rb")
        item = {"type": "photo", "media": f"attach://{key}"}
        if i == 0:
            item["caption"] = f"{AGENT.get(agent, agent)}:\n{caption}"[:1000]
        media.append(item)
    try:
        _api("sendMediaGroup", data={"media": json.dumps(media)}, files=handles)
    finally:
        for h in handles.values():
            h.close()
