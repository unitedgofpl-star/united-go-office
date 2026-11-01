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


H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}


def _download(url: str, min_bytes: int = 15000) -> str | None:
    try:
        r = requests.get(url, headers=H, timeout=30)
        ct = r.headers.get("content-type", "image/jpeg").split(";")[0]
        if r.ok and ct.startswith("image/") and "svg" not in ct and len(r.content) >= min_bytes:
            return _uri(r.content, ct)
    except Exception as e:
        print(f"[cover] unduh gambar gagal: {e}")
    return None


def article_images(url: str | None, limit: int = 5) -> list[str]:
    """Foto dari artikel berita: og:image + foto di dalam isi artikel (resolusi terbesar)."""
    if not url:
        return []
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(requests.get(url, headers=H, timeout=20).text, "html.parser")
    except Exception as e:
        print(f"[cover] artikel gagal dibuka: {e}")
        return []
    urls = []
    for tag in (soup.find("meta", property="og:image"), soup.find("meta", attrs={"name": "twitter:image"})):
        if tag and tag.get("content"):
            urls.append(tag["content"])
    for img in soup.find_all("img"):
        cand = img.get("src") or img.get("data-src") or ""
        if img.get("srcset"):  # ambil versi terbesar
            parts = [x.strip().split(" ") for x in img["srcset"].split(",") if x.strip()]
            try:
                cand = max(parts, key=lambda x: int(x[1].rstrip("w")) if len(x) > 1 and x[1].endswith("w") else 0)[0]
            except Exception:
                cand = parts[-1][0]
        low = cand.lower()
        if cand.startswith("http") and not any(k in low for k in ("logo", "icon", "avatar", "sprite", ".svg", "placeholder", "grey-placeholder")):
            urls.append(cand)
    seen, out = set(), []
    for u in urls:
        key = u.split("?")[0].rsplit("/", 1)[-1]
        if key in seen:
            continue
        seen.add(key)
        d = _download(u)
        if d:
            out.append(d)
        if len(out) >= limit:
            break
    print(f"[cover] {len(out)} foto dari artikel")
    return out


_PLAYER_CACHE: dict = {}


def player_photo(code) -> str | None:
    """Foto potret pemain dari situs Premier League (PNG transparan)."""
    if not code:
        return None
    if code in _PLAYER_CACHE:
        return _PLAYER_CACHE[code]
    res = None
    for u in (f"https://resources.premierleague.com/premierleague25/photos/players/110x140/{code}.png",
              f"https://resources.premierleague.com/premierleague/photos/players/250x250/p{code}.png",
              f"https://resources.premierleague.com/premierleague/photos/players/110x140/p{code}.png"):
        res = _download(u, 3000)
        if res:
            break
    _PLAYER_CACHE[code] = res
    return res


def get_cover(title: str, kind: str = "", topic: str | None = None, *_, **__) -> dict:
    """Cover dari kiriman Telegram atau OpenAI. Foto berita diurus office/photos.py."""
    return from_inbox() or from_openai(title, kind, topic) or {"photo": None, "cutout": None, "src": None}
