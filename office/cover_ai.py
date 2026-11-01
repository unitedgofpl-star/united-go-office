"""Gambar untuk poster slide pertama.

Urutan sumber:
1. inbox/ — gambar yang kamu kirim ke bot Telegram.
     cover.jpg         → dipakai penuh (layout "foto")
     cover_potong.jpg  → pemain dipotong otomatis dari latarnya (layout "potong")
   Dipakai sekali lalu dihapus.
2. OpenAI Images API — hanya jika secret OPENAI_API_KEY diisi (berbayar per gambar).
3. Foto dari artikel berita — hanya jika config desain.foto_dari_berita: true
   (foto berita milik kantor berita/fotografer; risiko hak cipta tanggung sendiri).
4. Tidak ada → poster tipografi (gratis).
Hasil: {"photo": data-uri|None, "cutout": data-uri|None, "src": str|None}
"""
import base64
import io
import os
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
INBOX = ROOT / "inbox"

STYLE = ("Poster olahraga gaya desain grafis sepak bola modern: pencahayaan stadion dramatis, sinar lampu, "
         "efek halftone, warna merah tua, hitam dan aksen kuning, komposisi potret 4:5 dengan ruang kosong "
         "di sepertiga bawah untuk judul. Tanpa teks, tanpa logo klub, tanpa watermark.")


def prompt_for(title: str, kind: str = "", topic: str | None = None) -> str:
    """Prompt siap-tempel ke ChatGPT (juga dipakai bila API aktif)."""
    subject = topic or title
    return (f"Buatkan gambar untuk cover Instagram ukuran 1080x1350 (rasio 4:5) akun fans Manchester United "
            f"'United Go' dengan tema: \"{subject}\". {STYLE}")


def _uri(raw: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(raw).decode()}"


def cut_out(raw: bytes) -> bytes | None:
    """Potong objek utama (pemain) dari latar. Gratis, jalan di GitHub Actions."""
    try:
        from rembg import new_session, remove
        out = remove(raw, session=new_session(os.getenv("REMBG_MODEL", "isnet-general-use")))
        from PIL import Image  # rapikan: buang area transparan berlebih
        im = Image.open(io.BytesIO(out)).convert("RGBA")
        box = im.getchannel("A").point(lambda a: 255 if a > 20 else 0).getbbox()
        if not box:
            return None
        buf = io.BytesIO()
        im.crop(box).save(buf, "PNG")
        return buf.getvalue()
    except Exception as e:
        print(f"[cover] gagal memotong foto ({e}) → pakai foto penuh")
        return None


def from_inbox() -> dict | None:
    for name in ("cover_potong.jpg", "cover.jpg", "cover.jpeg", "cover.png"):
        f = INBOX / name
        if f.exists() and f.stat().st_size > 1000:
            raw = f.read_bytes()
            f.unlink()  # sekali pakai
            mime = "image/png" if name.endswith("png") else "image/jpeg"
            res = {"photo": _uri(raw, mime), "cutout": None, "src": "telegram"}
            if "potong" in name:
                cut = cut_out(raw)
                if cut:
                    res["cutout"] = _uri(cut, "image/png")
                    res["src"] = "telegram (dipotong)"
            print(f"[cover] pakai gambar kiriman Telegram ({name})")
            return res
    return None


def from_openai(title: str, kind: str, topic: str | None) -> dict | None:
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        return None
    model = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1-mini")
    try:
        r = requests.post("https://api.openai.com/v1/images/generations",
                          headers={"Authorization": f"Bearer {key}"},
                          json={"model": model, "prompt": prompt_for(title, kind, topic),
                                "size": "1024x1536", "quality": os.getenv("OPENAI_IMAGE_QUALITY", "medium"), "n": 1},
                          timeout=180)
        if not r.ok:
            print(f"[cover] OpenAI error {r.status_code}: {r.text[:200]}")
            return None
        print(f"[cover] gambar dibuat oleh {model}")
        return {"photo": "data:image/png;base64," + r.json()["data"][0]["b64_json"], "cutout": None, "src": model}
    except Exception as e:
        print(f"[cover] OpenAI gagal: {e}")
        return None


def from_article(url: str | None) -> dict | None:
    if not url:
        return None
    try:
        from bs4 import BeautifulSoup
        h = {"User-Agent": "Mozilla/5.0"}
        soup = BeautifulSoup(requests.get(url, headers=h, timeout=20).text, "html.parser")
        tag = soup.find("meta", property="og:image") or soup.find("meta", attrs={"name": "twitter:image"})
        if not tag or not tag.get("content"):
            return None
        img = requests.get(tag["content"], headers=h, timeout=30)
        if not img.ok or len(img.content) < 5000:
            return None
        print("[cover] pakai foto dari artikel berita")
        return {"photo": _uri(img.content, img.headers.get("content-type", "image/jpeg")), "cutout": None, "src": "artikel"}
    except Exception as e:
        print(f"[cover] foto artikel gagal: {e}")
        return None


def get_cover(title: str, kind: str = "", topic: str | None = None, article_url: str | None = None,
              cfg: dict | None = None) -> dict:
    res = from_inbox() or from_openai(title, kind, topic)
    if not res and kind == "mu_news" and ((cfg or {}).get("desain") or {}).get("foto_dari_berita"):
        res = from_article(article_url)
    return res or {"photo": None, "cutout": None, "src": None}
