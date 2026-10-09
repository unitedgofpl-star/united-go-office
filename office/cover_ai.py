"""Cover bergambar untuk slide pertama.

Urutan sumber:
1. inbox/cover.jpg|png — gambar yang kamu kirim ke bot Telegram (misalnya buatan ChatGPT Go).
   Dipakai sekali lalu dihapus.
2. OpenAI Images API — hanya jika secret OPENAI_API_KEY diisi (berbayar per gambar).
3. Tidak ada → cover teks biasa (gratis).
"""
import base64
import os
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
INBOX = ROOT / "inbox"

STYLE = ("Ilustrasi poster sepak bola bergaya kartun cel-shaded tebal, nuansa merah tua, hitam dan aksen kuning, "
         "pencahayaan stadion dramatis, komposisi potret 4:5 dengan ruang kosong di bagian atas untuk judul. "
         "Tanpa teks, tanpa logo klub, tanpa wajah pemain asli, tanpa watermark.")


def prompt_for(title: str, kind: str = "", topic: str | None = None) -> str:
    """Prompt siap-tempel ke ChatGPT (juga dipakai bila API aktif)."""
    subject = topic or title
    return (f"Buatkan gambar cover Instagram ukuran 1080x1350 (rasio 4:5) untuk akun fans Manchester United "
            f"'United Go' dengan tema: \"{subject}\". {STYLE}")


def _data_uri(raw: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(raw).decode()}"


def from_inbox() -> tuple[str | None, str | None]:
    for name, mime in (("cover.jpg", "image/jpeg"), ("cover.jpeg", "image/jpeg"), ("cover.png", "image/png")):
        f = INBOX / name
        if f.exists() and f.stat().st_size > 1000:
            uri = _data_uri(f.read_bytes(), mime)
            f.unlink()  # sekali pakai
            print(f"[cover] pakai gambar kiriman Telegram ({name})")
            return uri, "telegram"
    return None, None


def from_openai(title: str, kind: str, topic: str | None) -> tuple[str | None, str | None]:
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        return None, None
    model = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1-mini")
    try:
        r = requests.post("https://api.openai.com/v1/images/generations",
                          headers={"Authorization": f"Bearer {key}"},
                          json={"model": model, "prompt": prompt_for(title, kind, topic),
                                "size": "1024x1536", "quality": os.getenv("OPENAI_IMAGE_QUALITY", "medium"), "n": 1},
                          timeout=180)
        if not r.ok:
            print(f"[cover] OpenAI error {r.status_code}: {r.text[:200]}")
            return None, None
        b64 = r.json()["data"][0]["b64_json"]
        print(f"[cover] gambar dibuat oleh {model}")
        return f"data:image/png;base64,{b64}", model
    except Exception as e:
        print(f"[cover] OpenAI gagal: {e}")
        return None, None


def get_cover(title: str, kind: str = "", topic: str | None = None) -> tuple[str | None, str | None]:
    uri, src = from_inbox()
    if uri:
        return uri, src
    return from_openai(title, kind, topic)
