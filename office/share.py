"""PENYEBAR — membagikan BERITA MU yang sudah tayang ke grup.

1. Grup / channel Telegram  → otomatis penuh (bot mengirim semua slide + ringkasan + link IG).
   Isi ID grup di config.yaml → berbagi.grup_telegram (bot harus jadi anggota/admin grup itu).
2. Grup WhatsApp:
   a. Gratis (default): admin menerima tombol "Bagikan ke WhatsApp" di Telegram.
      Sekali ketuk → WhatsApp terbuka dengan pesan siap kirim → pilih grup → kirim.
      (WhatsApp tidak menyediakan cara resmi & gratis untuk bot mengirim ke grup.)
   b. Otomatis penuh (opsional, berbayar, tidak resmi): lewat layanan Fonnte.
      Secret FONNTE_TOKEN di GitHub + config.yaml → berbagi.grup_whatsapp_id (contoh 120363xxxxxxxx@g.us).
      Risiko: nomor WhatsApp yang dipakai bisa diblokir WhatsApp.
"""
import json
import os
import urllib.parse
from pathlib import Path

import requests

from office import notify


def message(post: dict, links: dict, handle: str) -> str:
    lines = [f"🔴 {post.get('title', '').strip()}", ""]
    for s in post.get("slides", [])[:5]:
        h = (s.get("heading") or "").strip()
        if h:
            lines.append(f"• {h}")
    lines.append("")
    if links.get("instagram"):
        lines.append(f"📸 Selengkapnya: {links['instagram']}")
    elif links.get("facebook"):
        lines.append(f"📘 Selengkapnya: {links['facebook']}")
    lines.append(f"Ikuti {handle} untuk kabar MU & tips FPL tiap hari 🔥")
    return "\n".join(lines).strip()


def _tg(method: str, chat: str, **kw):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        return None
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/{method}", data={"chat_id": chat, **kw.pop("data", {})},
                          timeout=90, **kw)
        if not r.ok:
            print(f"[share] Telegram {method} ke {chat} gagal: {r.status_code} {r.text[:200]}")
        return r
    except Exception as e:
        print(f"[share] Telegram error: {e}")
        return None


def to_telegram_groups(files: list[Path], text: str, groups: list[str]) -> int:
    sent = 0
    for g in groups:
        media, handles = [], {}
        try:
            for i, f in enumerate(files[:10]):
                handles[f"f{i}"] = open(f, "rb")
                item = {"type": "photo", "media": f"attach://f{i}"}
                if i == 0:
                    item["caption"] = text[:1000]
                media.append(item)
            r = _tg("sendMediaGroup", g, data={"media": json.dumps(media)}, files=handles)
            sent += bool(r is not None and r.ok)
        finally:
            for h in handles.values():
                h.close()
    return sent


def to_whatsapp_auto(text: str, group: str | None) -> bool:
    token = os.getenv("FONNTE_TOKEN")
    if not (token and group):
        return False
    try:
        r = requests.post("https://api.fonnte.com/send", headers={"Authorization": token},
                          data={"target": group, "message": text}, timeout=60)
        ok = r.ok and '"status":true' in r.text.replace(" ", "")
        print(f"[share] WhatsApp (Fonnte): {'terkirim' if ok else 'gagal ' + r.text[:200]}")
        return ok
    except Exception as e:
        print(f"[share] WhatsApp (Fonnte) error: {e}")
        return False


def whatsapp_button(text: str):
    """Kirim tombol 'Bagikan ke WhatsApp' ke admin."""
    url = "https://wa.me/?text=" + urllib.parse.quote(text)
    kb = {"inline_keyboard": [[{"text": "📲 Bagikan ke grup WhatsApp", "url": url}]]}
    chat = os.getenv("TELEGRAM_CHAT_ID")
    if chat:
        _tg("sendMessage", chat, data={"text": "📲 Yoga: Berita sudah tayang. Ketuk tombol di bawah, pilih grup WhatsApp, lalu kirim.",
                                       "reply_markup": json.dumps(kb)})


def share_news(files: list[Path], post: dict, links: dict, cfg: dict) -> str:
    b = cfg.get("berbagi") or {}
    if b.get("aktif") is False:
        return "Berbagi ke grup dimatikan"
    text = message(post, links, cfg["brand"]["handle"])
    groups = [str(g).strip() for g in (b.get("grup_telegram") or []) if str(g).strip()]
    groups += [g.strip() for g in os.getenv("TELEGRAM_GROUP_ID", "").split(",") if g.strip()]
    n = to_telegram_groups(files, text, groups)
    wa = to_whatsapp_auto(text, str(b.get("grup_whatsapp_id") or os.getenv("WA_GROUP_ID") or "").strip() or None)
    if not wa and b.get("tombol_whatsapp", True):
        whatsapp_button(text)
    hasil = []
    if n:
        hasil.append(f"{n} grup Telegram")
    hasil.append("grup WhatsApp" if wa else "tombol WhatsApp ke admin")
    summary = "Dibagikan ke " + " + ".join(hasil)
    print(f"[share] {summary}")
    return summary
