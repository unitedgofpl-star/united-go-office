"""REZA — Agen Video Reels (FYP Manchester United).

Alur satu reels (±30–40 detik, 1080x1920, 30 fps):
  1. Ambil berita MU terbaru (Dimas/Scout) yang belum pernah dibuat reels.
  2. Gemini menulis NASKAH FYP: hook 2 detik pertama, 4–6 adegan cepat, penutup berupa pertanyaan
     (memancing komentar) + ajakan follow. Fakta hanya dari artikel.
  3. Suara narator bahasa Indonesia gratis (edge-tts) + waktu tiap kata untuk teks karaoke.
  4. Visual BEBAS LISENSI & Full HD (office/media_bebas.py): foto tokoh dari Wikimedia Commons/Openverse
     (dicek AI), video stok sinematik dari Pexels/Pixabay. Tidak memakai foto kantor berita.
  5. Video dirakit dengan REMOTION (folder reels-remotion/, React): zoom pelan ke arah wajah, judul "pop",
     teks karaoke gaya TikTok, kilatan transisi, progress bar, logo United Go. Musik opsional dari folder musik/.
     Bila Remotion gagal, otomatis memakai mesin cadangan (perakit frame Python + ffmpeg).
  6. Diposting ke Instagram Reels + Facebook Reels (upload langsung, tanpa hosting),
     atau disimpan sebagai draft dan dikirim ke Telegram untuk dicek dulu.
"""
import asyncio
import base64
import io
import json
import math
import os
import random
import re
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
FONTS = ROOT / "templates" / "fonts"
TZ = ZoneInfo("Asia/Jakarta")
W, H, FPS = 1080, 1920, 30
G = "https://graph.facebook.com/v21.0"
STATE = ROOT / "data" / "reels_state.json"
DRAFT = ROOT / "drafts" / "reels"
VOICES = {"pria": "id-ID-ArdiNeural", "wanita": "id-ID-GadisNeural"}
DEFAULTS = {"mode": "langsung", "suara": "pria", "kecepatan": "+16%", "musik_volume": 0.10}
RED, YELLOW, WHITE, BLACK = (218, 41, 28), (251, 225, 34), (255, 255, 255), (0, 0, 0)

SYSTEM = """Kamu kreator video pendek berita bola Indonesia paling viral (gaya kanal berita bola YouTube Shorts/Reels),
admin akun fans Manchester United @unitedgo.id.
Aturan video FYP:
- Kalimat pertama = HOOK: langsung ke fakta paling heboh/kontroversial, tanpa basa-basi ("Halo guys" DILARANG).
- Gaya narator berita bola: cepat, padat, dramatis, kalimat pendek, bahasa Indonesia santai (boleh "parah", "gila").
- 5 sampai 7 adegan, tiap adegan 1-2 kalimat (maks 24 kata), total narasi 110-150 kata (sekitar 45-55 detik).
- Alur: hook → kronologi/fakta → dampak/angka → reaksi/tekanan → pertanyaan besar.
- Tutup dengan PERTANYAAN yang memancing debat di komentar + ajakan follow United Go.
- FAKTA hanya dari artikel/data yang diberikan. Jangan mengarang skor, angka, kutipan, atau rumor baru. Tulis ulang, jangan menyalin.
- Nama pemain ditulis lengkap dengan ejaan aslinya."""


# ---------------------------------------------------------------- utilitas
def _cfg(cfg: dict) -> dict:
    return {**DEFAULTS, **(cfg.get("reels") or {})}


def _state() -> dict:
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {"used": [], "log": []}


def _save_state(s: dict):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    s["used"] = s.get("used", [])[-80:]
    s["log"] = s.get("log", [])[-40:]
    STATE.write_text(json.dumps(s, ensure_ascii=False, indent=1))


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _duration(path: Path) -> float:
    """Durasi ASLI audio dengan cara memutar (decode) seluruh file. Angka 'Duration' di header MP3 dari edge-tts
    hanya perkiraan dari bitrate dan sering lebih pendek → dulu video selesai duluan padahal narasi masih jalan."""
    out = subprocess.run([_ffmpeg(), "-v", "info", "-i", str(path), "-f", "null", "-"], capture_output=True, text=True).stderr
    times = re.findall(r"time=(\d+):(\d+):([\d.]+)", out)
    if times:
        h, m, sec = times[-1]
        return int(h) * 3600 + int(m) * 60 + float(sec)
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    for f in (FONTS / f"{name}.ttf", FONTS / "anton.ttf"):
        if f.exists():
            return ImageFont.truetype(str(f), size)
    return ImageFont.load_default()


def _wrap(text: str, font, maxw: int) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if font.getlength(t) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _tg(method: str, **kw):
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
            r = requests.post(f"https://api.telegram.org/bot{token}/{method}", data=data, files=files, timeout=180, **kw)
            if not r.ok:
                print(f"[reza] Telegram {method} gagal: {r.status_code} {r.text[:200]}")
            return r
        except Exception as e:
            print(f"[reza] Telegram error (percobaan {attempt + 1}/3): {e}")
            time.sleep(5 * (attempt + 1))
    return None


def say(text: str):
    _tg("sendMessage", data={"text": f"🎬 Reza: {text}"[:4000]})


# ---------------------------------------------------------------- catatan kerja untuk Markas 3D
_RUN: dict | None = None


def run_start(label: str):
    global _RUN
    now = datetime.now(TZ)
    _RUN = {"id": now.strftime("%Y%m%d_%H%M%S") + "_reels", "task": "reels", "kind": "reels", "label": label,
            "started": now.isoformat(timespec="seconds"), "steps": [], "error": None}


def step(agent: str, msg: str, ok: bool = True):
    print(f"[{agent}] {msg}")
    if _RUN is not None:
        _RUN["steps"].append({"agent": agent, "msg": msg[:200], "ok": ok, "t": datetime.now(TZ).isoformat(timespec="seconds")})


def run_update(**kw):
    if _RUN is not None:
        _RUN.update(kw)


def run_fail(e):
    if _RUN is not None:
        _RUN["error"] = _clean(e)
        step("reels", f"Gagal: {_RUN['error']}", ok=False)
    run_save()


def run_save():
    """Disimpan ke output/reels_status.json; workflow mengirimnya ke repo Markas (reels.json)."""
    if _RUN is None:
        return
    _RUN["finished"] = datetime.now(TZ).isoformat(timespec="seconds")
    (ROOT / "output").mkdir(exist_ok=True)
    (ROOT / "output" / "reels_status.json").write_text(json.dumps(_RUN, ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- 1. naskah
# 3 video per hari, masing-masing beda sudut pandang supaya tidak mengulang
FORMAT_KE = {
    1: {"nama": "Berita Terbaru", "kata": []},
    2: {"nama": "Laga & Data", "kata": ["beat", "win", "won", "draw", "defeat", "lost", "loss", "victory", "comeback", "rating",
                                         "match", "game", "goal", "vs", "kalah", "menang", "imbang", "result", "player ratings", "derby"]},
    3: {"nama": "Transfer & Opini", "kata": ["transfer", "sign", "bid", "target", "contract", "deal", "linked", "rumour", "rumor",
                                              "agent", "move", "exit", "loan", "january", "why", "verdict", "analysis", "future"]},
}


def _pick_news(news: list, ke: int) -> list:
    kata = FORMAT_KE.get(ke, FORMAT_KE[1])["kata"]
    if not kata:
        return news
    hit = [n for n in news if any(k in n["title"].lower() for k in kata)]
    return hit + [n for n in news if n not in hit]


def write_script(cfg: dict, topic: str | None, ke: int = 1) -> dict | None:
    from office import llm
    from office.agents.match_data import describe, mu_matches
    from office.agents.scout import Scout
    st = _state()
    scout = Scout(cfg)
    if ke not in FORMAT_KE:  # otomatis (1 video/hari): habis laga → Laga & Data, selain itu berita / transfer bergantian
        try:
            m0 = mu_matches(cfg)
        except Exception:
            m0 = None
        ke = 1 if datetime.now(TZ).weekday() % 2 == 0 else 3  # berita terbaru / transfer & opini bergantian
        step("manager", f"Format video hari ini dipilih otomatis: {FORMAT_KE[ke]['nama']}")
    used = set(st.get("used", []))
    news = [n for n in scout.news(limit=80, topic=topic) if n["title"][:80] not in used][:20]
    news = _pick_news(news, ke) if not topic else news
    match = None
    try:
        match = mu_matches(cfg)
    except Exception as e:
        print(f"[reza] data laga gagal: {e}")
    data_txt = describe(match)
    fmt = FORMAT_KE.get(ke, FORMAT_KE[1])["nama"]
    if not news and not (ke == 2 and data_txt):
        step("scout", "Belum ada berita MU baru untuk dibuat reels")
        return None
    if news:
        main = news[0]
        step("scout", f"Video {ke} ({fmt}) — berita: {main['title'][:100]} ({main.get('source', '')})")
        body = scout.article(main["link"])
        sumber = f"Judul: {main['title']}\nSumber: {main.get('source', '')}\nIsi artikel:\n{body[:2600]}"
    else:  # video data murni: form & laga berikutnya
        main = {"title": f"Form MU {datetime.now(TZ):%d %b}", "link": "", "source": "Premier League"}
        step("scout", f"Video {ke} ({fmt}) — tanpa berita baru, pakai data laga resmi")
        sumber = "Tidak ada artikel. Buat video analisis FORM MU dari DATA RESMI di bawah."
    body_src = body if news else ""
    kartu_rule = (
        ("Data laga resmi (HANYA pakai angka dari sini):\n" + data_txt + "\n") if data_txt else "") + (
        'KARTU GRAFIS per adegan (pilih yang paling cocok dengan isi adegan, boleh kosong, tiap jenis maksimal sekali):\n'
        + ('- "skor": adegan membahas skor laga terakhir.\n- "form": adegan membahas tren hasil/performa tim.\n' if data_txt else '')
        + '- "pemain": adegan fokus ke SATU pemain (isi "foto" dengan nama lengkapnya) → kartu statistik musim ini.\n'
        '- "kutipan": adegan berisi ucapan tokoh → isi "kutipan" dengan kalimat ASLI yang PERSIS ada di artikel (bahasa aslinya, '
        'maks 25 kata) dan "kutipan_oleh" nama tokohnya. Jangan mengarang kutipan.\n'
        '- "transfer": adegan membahas transfer/kontrak → isi "status_transfer" 0=rumor,1=negosiasi,2=sepakat,3=resmi, '
        '"dari" dan "ke" (nama klub).\n'
        '- "angka": adegan dengan SATU angka penting dari artikel (mis. biaya transfer, jumlah laga) → isi "angka" (mis. £60 JUTA) '
        'dan "angka_label" (2-4 kata).\n')
    # skuad MU musim ini (data FPL resmi) → AI tidak menyebut pemain yang sudah pergi (mis. Onana)
    try:
        squad = [p.get("full") or p["name"] for p in scout.fpl_snapshot().get("players", []) if p.get("is_mu")]
    except Exception:
        squad = []
    squad_txt = ("Skuad Manchester United SAAT INI (gunakan nama dari sini atau yang disebut di artikel untuk \"foto\"; "
                 "JANGAN menyebut pemain yang sudah tidak di MU): " + ", ".join(squad[:40]) + "\n") if squad else ""
    prompt = (f"Buat naskah video pendek berita MU format '{fmt}'.\n{sumber}\n\n{squad_txt}{kartu_rule}\n"
              'Pilih "gaya" video yang PALING SESUAI isi: "breaking" (kabar mendadak/heboh: pemecatan, cedera parah, '
              'kartu merah, keputusan besar), "laga" (laporan/hasil/preview pertandingan), "transfer" (bursa transfer, kontrak, '
              'rumor pemain datang/pergi), "debat" (opini kontroversial, perbandingan, pertanyaan untuk fans), '
              '"berita" (kabar umum lainnya).\n' +
              (f"Arahan khusus dari admin: {topic}\n\n" if topic else "") +
              'Balas JSON: {"gaya": "berita|breaking|laga|transfer|debat", '
              '"tokoh_utama": "nama lengkap orang utama berita (untuk foto pembuka)", '
              '"tokoh_lain": ["3-5 nama lengkap pemain/pelatih MU lain yang relevan dengan berita, untuk variasi foto"], '
              '"judul": "judul pendek bahasa Indonesia, gaya clickbait sopan, maks 7 kata", '
              '"hook_teks": "label pembuka 2-4 kata huruf kapital, mis. MU MAKIN HANCUR!", '
              '"hook_narasi": "kalimat pembuka yang diucapkan, maks 14 kata, langsung ke inti paling heboh", '
              '"adegan": [{"teks": "label 2-4 kata", "narasi": "1-2 kalimat lisan (maks 24 kata)", '
              '"foto": "WAJIB: nama lengkap SATU orang paling relevan di adegan ini (ejaan asli, mis. Bruno Fernandes). Utamakan pemain/pelatih MU '
              'yang dibahas; usahakan orang BERBEDA tiap adegan; jangan pundit/jurnalis/komentator kecuali dia inti berita", '
              '"kartu": "skor|form|pemain|kutipan|transfer|angka|kosong", "kutipan": "", "kutipan_oleh": "", '
              '"status_transfer": 0, "dari": "", "ke": "", "angka": "", "angka_label": "", '
              '"broll": "2-4 kata BAHASA INGGRIS untuk video stok suasana yang cocok, mis. football stadium night"}], '
              '"poll": {"a": "pilihan A maks 5 kata", "b": "pilihan B maks 5 kata"} (isi bila gaya debat, selain itu null), '
              '"hook_broll": "2-4 kata bahasa Inggris", "penutup_broll": "2-4 kata bahasa Inggris", '
              '"penutup_teks": "2-5 kata", "penutup_narasi": "pertanyaan debat + ajakan follow United Go", '
              '"caption": "caption Instagram 2-3 kalimat + pertanyaan", "hashtags": ["#..."]}')
    data = llm.ask_json(prompt, SYSTEM, fallback={})
    if not data or not data.get("adegan") or not data.get("hook_narasi"):
        step("reels", f"AI tidak memberi naskah yang valid ({llm.LAST})", ok=False)
        return None
    data["adegan"] = [a for a in data["adegan"] if a.get("narasi")][:8]

    # ---- validasi tokoh foto: harus ada di artikel atau skuad MU saat ini ----
    from office.photos import _key_tokens, tokens as _tok
    known = _tok(body_src) | set().union(*[_tok(x) for x in squad]) if squad else _tok(body_src)
    def _valid(name):
        k = _key_tokens(name or "")
        return bool(k) and k <= known
    pool = [x for x in (data.get("tokoh_lain") or []) + squad if _valid(x)]
    for a in data["adegan"]:
        if a.get("foto") and not _valid(a["foto"]):
            print(f"[reza] tokoh '{a['foto']}' tidak ada di artikel/skuad MU → diganti")
            a["foto"] = next((x for x in pool if x not in [b.get("foto") for b in data["adegan"]]), "")
    if data.get("tokoh_utama") and not _valid(data["tokoh_utama"]):
        data["tokoh_utama"] = ""
    data["tokoh_lain"] = [x for x in (data.get("tokoh_lain") or []) if _valid(x)]

    # ---- validasi kartu: hanya data yang benar-benar ada (tidak dikarang) ----
    def _n(t):
        return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", str(t or "").lower())).strip()
    src_n = _n(body_src)
    seen = set()
    for a in data["adegan"]:
        k = str(a.get("kartu") or "").strip().lower()
        ok = False
        if k == "skor":
            # kartu skor HANYA bila berita ini memang soal laga terakhir itu (lawannya disebut di judul) dan baru saja selesai
            L = (match or {}).get("last") or {}
            opp = [t for t in (L.get("home"), L.get("away")) if t and t.get("short") != "MUN"]
            title_tok = _tok((data.get("news") or main or {}).get("title", "") + " " + str(data.get("judul", "")))
            ok = bool(L and match.get("last_recent") and opp and (_tok(opp[0].get("name", "")) & title_tok))
        elif k == "form":
            ok = False  # daftar 5 hasil terakhir terlalu sering berulang → tidak dipakai
        elif k == "pemain":
            ok = bool((a.get("foto") or "").strip())
        elif k == "kutipan":
            q = _n(a.get("kutipan"))
            ok = len(q.split()) >= 5 and q in src_n and bool(a.get("kutipan_oleh"))
        elif k == "transfer":
            ok = str(a.get("status_transfer", "")).strip() in ("0", "1", "2", "3")
        elif k == "angka":
            digits = re.findall(r"\d+", str(a.get("angka") or ""))
            ok = bool(digits) and all(d in (body_src + data_txt) for d in digits)
        a["kartu"] = k if ok and k not in seen else ""
        if a["kartu"]:
            seen.add(k)
    # ---- maksimal 1 kartu grafis per video; kartu data (skor/form/angka) tidak dipakai 2 video berturut-turut ----
    prio = ["pemain", "transfer", "kutipan", "skor", "angka", "form"]
    data_cards = {"skor", "form", "angka"}
    last_cards = set(st.get("kartu_terakhir", []))
    chosen = None
    for k in prio:
        if k in seen and not (k in data_cards and last_cards & data_cards):
            chosen = k
            break
    for a in data["adegan"]:  # tiap jenis kartu hanya ada di 1 adegan (sudah dijamin di atas)
        if a["kartu"] != chosen:
            a["kartu"] = ""
    seen = {chosen} if chosen else set()
    st["kartu_terakhir"] = list(seen)
    # ---- gaya video sesuai isi (dan tidak sama terus) ----
    gaya = str(data.get("gaya") or "").strip().lower()
    if gaya not in ("berita", "breaking", "laga", "transfer", "debat"):
        gaya = {2: "laga", 3: "transfer"}.get(ke, "berita")
    if "transfer" in seen and gaya == "berita":
        gaya = "transfer"
    if "skor" in seen and gaya == "berita":
        gaya = "laga"
    last = st.get("gaya_terakhir", [])
    if gaya == "berita" and last[-1:] == ["berita"]:
        gaya = "debat" if data.get("poll") else "breaking"  # hindari tampilan yang sama 2 hari berturut-turut
    data["gaya"] = gaya
    st["gaya_terakhir"] = (last + [gaya])[-5:]
    _save_state(st)
    poll = data.get("poll") if isinstance(data.get("poll"), dict) else None
    data["poll"] = poll if gaya == "debat" and poll and poll.get("a") and poll.get("b") else None
    data["_match"] = match
    data["news"], data["related"], data["source"] = main, news[1:4], main.get("source", "")
    step("reels", f"Naskah \"{data.get('judul')}\" · gaya {data['gaya'].upper()}: hook + {len(data['adegan'])} adegan"
                  + (f", kartu {', '.join(a['kartu'] for a in data['adegan'] if a['kartu'])}" if any(a['kartu'] for a in data['adegan']) else "")
                  + f" ({llm.LAST})")
    run_update(title=data.get("judul"), llm=llm.LAST)
    return data


# ---------------------------------------------------------------- 2. suara
async def _tts_async(text: str, voice: str, rate: str, mp3: Path) -> list:
    import edge_tts
    try:
        comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    except TypeError:
        comm = edge_tts.Communicate(text, voice, rate=rate)
    words = []
    with open(mp3, "wb") as f:
        async for ch in comm.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append([ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]])
    return words


def _even_words(text: str, dur: float) -> list:
    ws = text.split()
    total = sum(len(w) + 2 for w in ws) or 1
    t, out = 0.1, []
    span = max(dur - 0.2, 0.5)
    for w in ws:
        d = span * (len(w) + 2) / total
        out.append([t, t + d, w])
        t += d
    return out


def voice_segments(texts: list[str], rc: dict, work: Path) -> tuple[Path | None, list]:
    """Satu file suara per segmen → digabung. Hasil: (audio, [{start, dur, words}])."""
    voice = VOICES.get(rc["suara"], rc["suara"])
    segs, files, gap = [], [], 0.18
    t = 0.0
    for i, text in enumerate(texts):
        mp3 = work / f"seg{i}.mp3"
        words, dur = [], 0.0
        for attempt in range(3):
            try:
                words = asyncio.run(_tts_async(text, voice, rc["kecepatan"], mp3))
                dur = _duration(mp3)
                if dur > 0.3:
                    break
            except Exception as e:
                print(f"[reza] suara gagal (coba {attempt + 1}): {e}")
                time.sleep(2)
        if dur <= 0.3:  # tanpa suara: waktu baca ±2,7 kata/detik
            dur, words, mp3 = max(2.2, len(text.split()) / 2.7), [], None
        if not words:
            words = _even_words(text, dur)
        segs.append({"start": t, "dur": dur + gap, "words": [[a + t, b + t, w] for a, b, w in words]})
        files.append((mp3, dur + gap))
        t += dur + gap
    if not any(f for f, _ in files):
        return None, segs
    # gabungkan; segmen tanpa suara diisi hening
    out = work / "narasi.m4a"
    args, filt = [_ffmpeg(), "-y"], []
    for i, (f, d) in enumerate(files):
        if f:
            args += ["-i", str(f)]
        else:
            args += ["-f", "lavfi", "-t", f"{d:.3f}", "-i", "anullsrc=r=48000:cl=mono"]
        # tiap segmen dibuat PERSIS d detik (dipad lalu dipotong) → narasi selalu sinkron dengan adegan
        filt.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono,apad=whole_dur={d:.3f},atrim=0:{d:.3f}[a{i}]")
    filt.append("".join(f"[a{i}]" for i in range(len(files))) + f"concat=n={len(files)}:v=0:a=1[out]")
    args += ["-filter_complex", ";".join(filt), "-map", "[out]", "-c:a", "aac", "-b:a", "160k", str(out)]
    subprocess.run(args, check=True, capture_output=True)
    return out, segs


# ---------------------------------------------------------------- 3. gambar
def _img_from_uri(uri: str | None) -> Image.Image | None:
    if not uri:
        return None
    try:
        return Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))).convert("RGB")
    except Exception:
        return None


def _cover_fit(im: Image.Image, w: int, h: int) -> Image.Image:
    s = max(w / im.width, h / im.height)
    im = im.resize((max(w, int(im.width * s)), max(h, int(im.height * s))), Image.LANCZOS)
    x, y = (im.width - w) // 2, int((im.height - h) * 0.3)
    return im.crop((x, y, x + w, y + h))


def designed_bg(seed: int, word: str) -> Image.Image:
    """Latar tanpa foto: gradasi merah-hitam, sinar stadion, garis miring, kata raksasa samar."""
    rnd = random.Random(seed)
    im = Image.new("RGB", (W, H), (12, 2, 6))
    d = ImageDraw.Draw(im)
    for y in range(H):  # gradasi vertikal
        k = y / H
        d.line([(0, y), (W, y)], fill=(int(120 * (1 - k) + 14 * k), int(10 * (1 - k)), int(14 * (1 - k) + 8 * k)))
    rays = Image.new("L", (W, H), 0)
    rd = ImageDraw.Draw(rays)
    for i in range(14):
        a = math.radians(55 + i * 5 + rnd.uniform(-1, 1))
        rd.polygon([(W / 2, -200), (W / 2 + 2600 * math.cos(a) - 40, 2600 * math.sin(a)),
                    (W / 2 + 2600 * math.cos(a) + 40, 2600 * math.sin(a))], fill=34)
    im.paste((255, 255, 255), (0, 0), rays.filter(ImageFilter.GaussianBlur(8)))
    ghost = Image.new("L", (W, H), 0)
    gd = ImageDraw.Draw(ghost)
    gf = _font("anton", 420)
    gd.text((W / 2, H * 0.42), word.upper()[:7], font=gf, anchor="mm", fill=0, stroke_width=4, stroke_fill=40)
    im.paste((255, 255, 255), (0, 0), ghost)
    for i in range(-2, 8):  # garis miring merah
        y0 = 1450 + i * 70
        d.polygon([(0, y0), (W, y0 - 260), (W, y0 - 230), (0, y0 + 30)], fill=(150, 18, 14))
    return im


def _grad_mask(top: bool) -> Image.Image:
    """Bayangan halus atas/bawah agar teks selalu terbaca di atas foto/video."""
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    if top:
        for y in range(560):
            d.line([(0, y), (W, y)], fill=int(175 * (1 - y / 560) ** 1.6))
    else:
        for y in range(1000, H):
            d.line([(0, y), (W, y)], fill=int(205 * ((y - 1000) / (H - 1000)) ** 1.3))
    return m


TOP_SHADE, BOTTOM_SHADE = None, None


class ClipReader:
    """Membaca klip video stok sebagai frame 1080x1920 (dipotong tengah, diulang bila pendek)."""

    def __init__(self, path: Path, seconds: float, slow: float = 1.0):
        vf = f"setpts={slow}*PTS,scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS}"
        self.proc = subprocess.Popen([_ffmpeg(), "-loglevel", "error", "-stream_loop", "-1", "-i", str(path), "-t", f"{seconds + 1:.2f}",
                                      "-vf", vf, "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.last = None

    def read(self) -> Image.Image:
        buf = self.proc.stdout.read(W * H * 3)
        if len(buf) == W * H * 3:
            self.last = Image.frombytes("RGB", (W, H), buf)
        return (self.last or Image.new("RGB", (W, H), (10, 10, 14))).copy()

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()


class Scene:
    """Satu segmen video. Latar: klip video stok, foto bebas lisensi, atau desain grafis."""

    def __init__(self, kind: str, media: dict | None, title: str, seg: dict, seed: int):
        self.kind, self.title, self.seg = kind, title, seg
        self.credit = (media or {}).get("credit", "")
        self.n = max(1, int(round(seg["dur"] * FPS)))
        self.clip, self.big, self.bg, self.box = None, None, None, None
        self.dim = Image.new("L", (W, H), {"hook": 95, "end": 120}.get(kind, 40))
        mtype = (media or {}).get("type")
        self.mtype = {"clip": "video", "photo": "foto"}.get(mtype, "desain")
        if mtype == "clip":
            self.clip = ClipReader(media["path"], self.n / FPS + 0.5, slow=1.25 if kind != "hook" else 1.0)
        elif mtype == "photo":
            photo = media["img"]
            if kind == "end":
                self.bg = ImageEnhance.Brightness(_cover_fit(photo, W, H).filter(ImageFilter.GaussianBlur(22))).enhance(0.7)
            elif photo.width / photo.height > 1.05 and kind == "body":
                # foto lebar: latar buram + foto tajam di tengah, dibingkai garis kuning tipis
                self.bg = ImageEnhance.Brightness(_cover_fit(photo, W, H).filter(ImageFilter.GaussianBlur(34))).enhance(0.5)
                ph = min(int(W * photo.height / photo.width), 1000)
                self.big = _cover_fit(photo, int(W * 1.1), int(ph * 1.1))
                self.box = (0, 600, W, 600 + ph)
            else:  # potret/persegi atau hook → layar penuh
                self.big = _cover_fit(photo, int(W * 1.18), int(H * 1.18))
        else:
            self.bg = designed_bg(seed, (title.split() or ["UNITED"])[0])
            self.dim = None

    def background(self, i: int) -> Image.Image:
        global TOP_SHADE, BOTTOM_SHADE
        if TOP_SHADE is None:
            TOP_SHADE, BOTTOM_SHADE = _grad_mask(True), _grad_mask(False)
        p = i / self.n
        if self.clip is not None:
            frame = self.clip.read()
        elif self.big is not None and self.box is None:
            # Ken Burns halus (koordinat pecahan, tanpa getar): zoom 1.00 → 1.10, geser pelan
            bw, bh = self.big.size
            z = 1.0 + 0.10 * p + (0.16 * max(0.0, 1 - i / 10) ** 2 if self.kind == "hook" else 0)
            cw, ch = bw / 1.18 / z, bh / 1.18 / z
            x = (bw - cw) * (0.5 + 0.12 * (p - 0.5) * (1 if self.seg["start"] % 2 < 1 else -1))
            y = (bh - ch) * 0.38
            frame = self.big.resize((W, H), Image.BILINEAR, box=(x, y, x + cw, y + ch))
        elif self.big is not None:
            frame = self.bg.copy()
            x0, y0, x1, y1 = self.box
            bw, bh = self.big.size
            z = 1.0 + 0.08 * p
            cw, ch = bw / 1.1 / z, bh / 1.1 / z
            x, y = (bw - cw) * (0.5 + 0.18 * (p - 0.5)), (bh - ch) * 0.5
            frame.paste(self.big.resize((x1 - x0, y1 - y0), Image.BILINEAR, box=(x, y, x + cw, y + ch)), (x0, y0))
            d = ImageDraw.Draw(frame)
            d.rectangle([0, y0 - 6, W, y0], fill=YELLOW)
            d.rectangle([0, y1, W, y1 + 6], fill=YELLOW)
        else:
            frame = self.bg.copy()
        if self.dim is not None and self.box is None:
            frame.paste((0, 0, 0), (0, 0, W, H), self.dim)
        frame.paste((0, 0, 0), (0, 0, W, H), TOP_SHADE)
        frame.paste((0, 0, 0), (0, 0, W, H), BOTTOM_SHADE)
        return frame

    def close(self):
        if self.clip is not None:
            self.clip.close()


# ---------------------------------------------------------------- 4. lapisan teks
class Painter:
    def __init__(self, handle: str):
        self.handle = handle
        self.f_title = _font("anton", 128)
        self.f_hook = _font("anton", 150)
        self.f_cap = _font("inter-black", 76)
        self.f_logo = _font("anton", 46)
        self.f_small = _font("inter-bold", 30)
        self.f_script = _font("kaushan", 92)
        self.f_credit = _font("inter-bold", 22)
        self._cache: dict = {}
        self.logo = self._logo()

    def _logo(self) -> Image.Image:
        im = Image.new("RGBA", (420, 150), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        w = self.f_logo.getlength("UNITED GO") + 36
        d.polygon([(14, 10), (14 + w, 10), (w, 78), (0, 78)], fill=RED)
        d.text((24, 44), "UNITED", font=self.f_logo, anchor="lm", fill=WHITE)
        d.text((24 + self.f_logo.getlength("UNITED "), 44), "GO", font=self.f_logo, anchor="lm", fill=YELLOW)
        d.text((4, 112), self.handle, font=self.f_small, anchor="lm", fill=WHITE, stroke_width=3, stroke_fill=BLACK)
        return im

    def block(self, text: str, font, maxw: int, last_yellow=True, stroke=10, gap=0.98) -> Image.Image:
        key = ("b", text, font.size, maxw)
        if key in self._cache:
            return self._cache[key]
        lines = _wrap(text.upper(), font, maxw)
        lh = int(font.size * gap)
        im = Image.new("RGBA", (W, lh * len(lines) + 40), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for k, line in enumerate(lines):
            y = 20 + k * lh + lh // 2
            words = line.split()
            if last_yellow and k == len(lines) - 1 and len(words) > 1:
                head, tail = " ".join(words[:-1]) + " ", words[-1]
                total = font.getlength(head + tail)
                x = (W - total) / 2
                d.text((x, y), head, font=font, anchor="lm", fill=WHITE, stroke_width=stroke, stroke_fill=BLACK)
                d.text((x + font.getlength(head), y), tail, font=font, anchor="lm", fill=YELLOW, stroke_width=stroke, stroke_fill=BLACK)
            else:
                d.text((W / 2, y), line, font=font, anchor="mm", fill=WHITE, stroke_width=stroke, stroke_fill=BLACK)
        self._cache[key] = im
        return im

    def caption(self, words: list[str], active: int) -> Image.Image:
        key = ("c", tuple(words), active)
        if key in self._cache:
            return self._cache[key]
        f = self.f_cap
        txt = [w.upper() for w in words]
        space = f.getlength(" ")
        total = sum(f.getlength(w) for w in txt) + space * (len(txt) - 1)
        if total > W - 100:  # terlalu panjang → kecilkan
            f = _font("inter-black", int(76 * (W - 100) / total))
            space = f.getlength(" ")
            total = sum(f.getlength(w) for w in txt) + space * (len(txt) - 1)
        im = Image.new("RGBA", (W, 160), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        x = (W - total) / 2
        for k, w in enumerate(txt):
            if k == active:  # kata yang sedang diucapkan: kotak merah + teks kuning
                wl = f.getlength(w)
                d.rounded_rectangle([x - 12, 80 - f.size * 0.62, x + wl + 12, 80 + f.size * 0.62], radius=14, fill=RED)
            d.text((x, 80), w, font=f, anchor="lm", fill=YELLOW if k == active else WHITE, stroke_width=7, stroke_fill=BLACK)
            x += f.getlength(w) + space
        self._cache[key] = im
        return im


def _chunks(words: list) -> list:
    """Kelompokkan kata jadi potongan 1-3 kata (berhenti di tanda baca)."""
    out, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= 3 or re.search(r"[.,!?;:]$", w[2]):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def _paste_scaled(frame: Image.Image, layer: Image.Image, cx: int, cy: int, s: float):
    if s != 1.0:
        layer = layer.resize((max(1, int(layer.width * s)), max(1, int(layer.height * s))), Image.BILINEAR)
    frame.paste(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)), layer)


def _ease_pop(t: float) -> float:  # 0→1 dengan sedikit memantul
    if t >= 1:
        return 1.0
    return 1 + 2.2 * (t - 1) ** 3 + 1.2 * (t - 1) ** 2


# ---------------------------------------------------------------- 5. render
def render(script: dict, cfg: dict, out_dir: Path) -> dict:
    rc = _cfg(cfg)
    from office.media_bebas import FreeMedia
    out_dir.mkdir(parents=True, exist_ok=True)
    work = out_dir / "_kerja"
    work.mkdir(exist_ok=True)
    scenes_txt = script["adegan"]
    texts = [script["hook_narasi"]] + [a["narasi"] for a in scenes_txt] + [script.get("penutup_narasi") or "Follow United Go!"]
    audio, segs = voice_segments(texts, rc, work)
    dur = sum(x["dur"] for x in segs)
    step("reels", (f"Suara narator {VOICES.get(rc['suara'], rc['suara']).split('-')[2].replace('Neural', '')} · {dur:.0f} dtk"
                   if audio else f"Tanpa suara narator (server suara tidak terjangkau) · {dur:.0f} dtk"))

    fm = FreeMedia(cfg, work)

    def media_for(k: int, subject: str, broll: str, text: str, prefer_video: bool) -> dict | None:
        """Urutan: klip milik sendiri → video Commons tokoh → foto tokoh → video stok suasana → foto suasana."""
        own = fm.library(ROOT, subject, broll)
        if own:
            if own["type"] == "photo":
                own["img"] = Image.open(own["path"]).convert("RGB")
            return own
        if subject:
            v = fm.commons_video(subject, f"tokoh{k}", text)
            if v:
                return {"type": "clip", "path": v[0], "credit": v[1], "src": f"video tokoh '{subject}'"}
            got = fm.photo_of(subject, text)
            if got:
                from office.photos import _is_person, cover_quality, identity_ok
                mime = "image/png" if got[0][:4] == b"\x89PNG" else "image/jpeg"
                idr = identity_ok(got[0], mime, subject) if _is_person(subject) else True
                if idr is None:  # identitas tidak bisa dipastikan → minimal harus foto orang yang jelas
                    q = cover_quality(got[0], mime)
                    idr = bool(q and q.get("orang") is True and q.get("layak") is not False)
                if not idr:
                    print(f"[reza] foto bebas '{subject}' ditolak: bukan foto {subject} yang jelas")
                else:
                    return {"type": "photo", "img": Image.open(io.BytesIO(got[0])).convert("RGB"), "credit": got[1], "src": "foto tokoh"}
        broll = broll or "soccer stadium"
        if prefer_video or subject:  # tokoh tanpa foto bebas → video suasana yang sesuai
            v = fm.video(broll, f"klip{k}", min_sec=3, text=text)
            if v:
                return {"type": "clip", "path": v[0], "credit": v[1], "src": f"video stok '{broll}'"}
        got = fm.atmosphere(broll, text)
        if got:
            return {"type": "photo", "img": Image.open(io.BytesIO(got[0])).convert("RGB"), "credit": got[1], "src": f"foto suasana '{broll}'"}
        if not (prefer_video or subject):
            v = fm.video(broll, f"klip{k}", min_sec=3, text=text)
            if v:
                return {"type": "clip", "path": v[0], "credit": v[1], "src": f"video stok '{broll}'"}
        return None

    # ---- FOTO BERITA (sama seperti postingan gambar): foto artikel + foto resmi pemain, orangnya dicek benar ----
    picker = None
    try:
        from office import photos as ph
        from office.agents.scout import Scout
        sc = Scout(cfg)
        snap_players = sc.fpl_snapshot().get("players", [])
        picker = ph.PhotoPicker((script.get("news") or {}).get("link"), script.get("related"), snap_players)
        all_news = sc.news(limit=80)  # untuk mencari foto tokoh dari artikel media olahraga lain
    except Exception as e:
        print(f"[reza] pemilih foto berita gagal: {e}")
        all_news = []
    searched: set = set()

    def more_articles(subject: str):
        """Tambah foto dari berita lain di media olahraga yang menyebut tokoh ini (BBC, Sky, MEN, dll.)."""
        if not picker or not subject or subject in searched:
            return
        searched.add(subject)
        from office.photos import _key_tokens, tokens as _tok
        key = _key_tokens(subject)
        hits = [n for n in all_news if key and key <= _tok(n["title"])]
        if hits:
            picker.extend(hits, limit=2)

    def news_photo(subject: str, text: str, cover: bool = False) -> dict | None:
        if not picker:
            return None
        try:
            if cover:
                got = picker.cover(subject)
                if got:
                    uri, credit, focal, kind = got
                else:
                    return None
            else:
                more_articles(subject)
                got = picker.pick(subject, text, need_person=True, prefer_photo=True) if subject else None
                if not got:
                    return None
                uri, kind, credit, focal = got
            raw = base64.b64decode(uri.split(",", 1)[1])
            img = Image.open(io.BytesIO(raw))
            if kind == "player":  # foto resmi pemain berlatar transparan → tampil "cutout" di atas latar bergaya
                return {"type": "cutout", "img": img.convert("RGBA"), "credit": credit, "src": f"foto resmi '{subject}'"}
            m = {"type": "photo", "img": img.convert("RGB"), "credit": credit, "src": f"foto berita '{subject or 'utama'}'"}
            if focal:
                m["focal"] = (focal[0], focal[1])
            return m
        except Exception as e:
            print(f"[reza] foto berita gagal: {e}")
            return None

    def match_photo(text: str) -> dict | None:
        """Foto pertandingan/berita dari media olahraga yang cocok dengan narasi adegan (dicek AI), walau bukan close-up tokoh."""
        if not picker:
            return None
        try:
            got = picker.pick("", text, need_person=True)
            if not got or got[1] != "photo":
                return None
            uri, kind, credit, focal = got
            img = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))).convert("RGB")
            m = {"type": "photo", "img": img, "credit": credit, "src": "foto pertandingan/berita"}
            if focal:
                m["focal"] = (focal[0], focal[1])
            return m
        except Exception as e:
            print(f"[reza] foto pertandingan gagal: {e}")
            return None

    def player_cutout(subject: str) -> dict | None:
        if not picker or not subject:
            return None
        try:
            uri = picker.player(subject)
            if uri:
                img = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))).convert("RGBA")
                return {"type": "cutout", "img": img, "credit": "Foto: Premier League", "src": f"foto resmi '{subject}'"}
        except Exception as e:
            print(f"[reza] foto resmi gagal: {e}")
        return None

    def seg_len(sg):
        return float(sg.get("dur", 0))

    main_subject = (script.get("tokoh_utama") or "").strip() or next((a.get("foto") for a in scenes_txt if a.get("foto")), "")
    # pembuka WAJIB bergambar: foto berita tokoh utama → foto pertandingan → foto tokoh → klip suasana → foto resmi
    hook_media = news_photo(main_subject, script["hook_narasi"], cover=True) or match_photo(script["hook_narasi"]) or \
        (news_photo(main_subject, script["hook_narasi"]) if main_subject else None) or \
        media_for(0, main_subject, script.get("hook_broll") or "football stadium crowd night", script["hook_narasi"], True) or \
        player_cutout(main_subject)
    plan = [("hook", hook_media, script.get("hook_teks") or script.get("judul", ""), segs[0], 1)]
    extra = [str(x).strip() for x in (script.get("tokoh_lain") or []) if str(x).strip()]
    used_subj = {main_subject.lower()} if main_subject else set()
    for k, a in enumerate(scenes_txt, 1):
        subj = (a.get("foto") or "").strip() or main_subject
        if subj.lower() in used_subj:  # tokoh sudah tampil → pakai tokoh relevan lain agar foto tidak sama terus
            alt = next((x for x in extra if x.lower() not in used_subj), None)
            if alt:
                subj = alt
        used_subj.add(subj.lower())
        # urutan: foto tokoh dari media olahraga → foto pertandingan artikel → foto bebas/klip → foto resmi profil
        m = news_photo(subj, a["narasi"]) or match_photo(a["narasi"]) or \
            media_for(k, subj, (a.get("broll") or "").strip(), a["narasi"], prefer_video=not subj) or player_cutout(subj)
        if m and m.get("type") in ("photo", "cutout") and seg_len(segs[k]) >= 3.5:
            alt = news_photo(subj, a["narasi"])  # foto ke-2 tokoh yang sama → gambar bergantian di adegan ini
            if not (alt and alt.get("type") == "photo") and (a.get("broll") or "").strip():
                # klip video stok (Pixabay/Pexels) yang cocok dengan suasana adegan → bergantian dengan foto tokoh
                alt = media_for(100 + k, "", a["broll"].strip(), a["narasi"], True)
                alt = alt if alt and alt.get("type") == "clip" else None
            if alt:
                m = {**m, "alt": alt}
        prev = plan[-1][1] if plan else None
        if m and prev and m is not prev and m.get("credit") and m.get("credit") == prev.get("credit") and m.get("type") == "photo":
            m = None  # foto yang sama persis dengan adegan sebelumnya → cari pengganti
        if not m and hook_media and hook_media.get("type") in ("photo", "cutout") and plan[-1][1] is not hook_media:
            m = hook_media  # lebih baik foto berita utama (dipotong beda) daripada latar kosong
        if not m:  # jangan pernah latar kosong: pakai ulang foto adegan sebelumnya (bukan yang persis sebelumnya)
            m = next((pm for _, pm, _, _, _ in reversed(plan[:-1]) if pm and pm.get("type") in ("photo", "cutout")), None) or \
                next((pm for _, pm, _, _, _ in plan if pm and pm.get("type") in ("photo", "cutout")), None)
        print(f"[reza] adegan {k}: tokoh={subj!r} → {m['src'] + ' · ' + m['credit'] if m else 'latar desain'}")
        plan.append(("body", m, a.get("teks", ""), segs[k], k + 1))
    end_media = media_for(99, "", script.get("penutup_broll") or "football fans cheering stadium", "", True) or hook_media or \
        next((pm for _, pm, _, _, _ in plan if pm and pm.get("type") in ("photo", "cutout", "clip")), None)
    if not hook_media:  # bila pembuka tetap kosong, pakai gambar adegan pertama yang ada
        first = next((pm for _, pm, _, _, _ in plan if pm), None) or end_media
        plan[0] = (plan[0][0], first, plan[0][2], plan[0][3], plan[0][4])
    if end_media and end_media["type"] == "clip" and end_media is hook_media:
        end_media = dict(end_media)
    plan.append(("end", end_media, script.get("penutup_teks") or "KOMEN DI BAWAH", segs[-1], 99))
    script["_credits"] = list(dict.fromkeys(fm.credits))
    srcs = [{"clip": "video", "photo": "foto", "cutout": "foto"}.get((m or {}).get("type"), "desain") for _, m, _, _, _ in plan]
    n_altclip = sum(1 for _, m, _, _, _ in plan if m and (m.get("alt") or {}).get("type") == "clip")
    step("reels", f"Visual: {srcs.count('foto')} foto berita/pemain, {srcs.count('video') + n_altclip} klip video, "
                  f"{srcs.count('desain')} latar desain")
    music = sorted([*ROOT.glob("musik/*.mp3"), *ROOT.glob("musik/*.m4a")])
    music_file = random.choice(music) if music else None

    # Mesin utama: REMOTION (animasi React, kualitas motion-graphics). Cadangan: perakit frame Python + ffmpeg.
    t0 = time.time()
    if os.getenv("REZA_MESIN", "remotion").lower() != "ffmpeg":
        try:
            from office.agents.reels_remotion import render_remotion
            cards = [None] + [a if a.get("kartu") else None for a in scenes_txt] + [None]
            got = render_remotion(plan, segs, audio, music_file, rc, cfg, out_dir, cards=cards,
                                  match=script.get("_match"), headline=script.get("hook_teks"),
                                  gaya=script.get("gaya"), poll=script.get("poll"))
            if got:
                step("reels", f"Video {got['seconds']:.0f} dtk 1080×1920 dirender dengan Remotion ({time.time() - t0:.0f} dtk)")
                return _finish(out_dir, work, got)
        except Exception as e:
            print(f"[reza] Remotion gagal → pakai mesin cadangan: {e}")
            step("reels", f"Remotion gagal ({str(e)[:80]}), pakai mesin cadangan", ok=False)

    def _flat(m):  # mesin cadangan belum mengenal "cutout" → tempel ke latar gelap
        if m and m.get("type") == "cutout":
            bg = Image.new("RGB", m["img"].size, (20, 12, 14))
            bg.paste(m["img"], (0, 0), m["img"])
            return {**m, "type": "photo", "img": bg}
        return m
    scenes = [Scene(kind, _flat(m), title, seg, seed) for kind, m, title, seg, seed in plan]
    painter = Painter(cfg["brand"]["handle"])
    total = sum(s.n for s in scenes)
    video = out_dir / "reels.mp4"
    cmd = [_ffmpeg(), "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    music = [music_file] if music_file else []
    grade = "[0:v]eq=contrast=1.06:saturation=1.12:gamma=0.98,vignette=angle=PI/7,format=yuv420p[v]"
    if audio:
        cmd += ["-i", str(audio)]
    if music:
        cmd += ["-stream_loop", "-1", "-i", str(music[0])]
    if audio and music:
        fc, amap = grade + f";[2:a]volume={rc['musik_volume']}[m];[1:a][m]amix=inputs=2:duration=first:normalize=0[a]", "[a]"
    elif music:
        fc, amap = grade + f";[1:a]volume={rc['musik_volume'] * 3}[a]", "[a]"
    else:
        fc, amap = grade, ("1:a" if audio else None)
    cmd += ["-filter_complex", fc, "-map", "[v]"] + (["-map", amap] if amap else [])
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-profile:v", "high", "-r", str(FPS), "-t", f"{total / FPS:.2f}"]
    if audio or music:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    cmd += ["-movflags", "+faststart", str(video)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    frame_no = 0
    thumb, prev_bg, last_bg = None, None, None
    try:
        for sc in scenes:
            chunks = _chunks(sc.seg["words"])
            title_layer = painter.block(sc.title, painter.f_hook if sc.kind == "hook" else painter.f_title, W - 120) if sc.title else None
            for i in range(sc.n):
                t = sc.seg["start"] + i / FPS
                frame = sc.background(i)
                # transisi halus: hanya LATAR yang crossfade dari adegan sebelumnya, teks tetap bersih
                if i < 9 and prev_bg is not None:
                    frame = Image.blend(prev_bg, frame, (i + 1) / 10)
                if i == sc.n - 1:
                    last_bg = frame.copy()
                # judul adegan (pop-in)
                if title_layer is not None:
                    s = 0.55 + 0.45 * _ease_pop(min(1, i / 7))
                    if sc.kind == "hook":
                        jitter = (random.Random(i).randint(-5, 5), random.Random(i + 7).randint(-5, 5)) if i < 14 else (0, 0)
                        _paste_scaled(frame, title_layer, W // 2 + jitter[0], 760 + jitter[1], s)
                    elif sc.kind == "end":
                        _paste_scaled(frame, title_layer, W // 2, 900, s)
                    else:
                        _paste_scaled(frame, title_layer, W // 2, 330 if sc.box else 420, s)
                if sc.kind == "hook":
                    chip = painter.block("KABAR MU", painter.f_logo, W, last_yellow=False, stroke=0)
                    frame.paste((218, 41, 28), (W // 2 - 130, 470, W // 2 + 130, 545))
                    _paste_scaled(frame, chip, W // 2, 508, 1.0)
                if sc.kind == "end":
                    d = ImageDraw.Draw(frame)
                    d.text((W / 2, 560), "Follow", font=painter.f_script, anchor="mm", fill=YELLOW, stroke_width=4, stroke_fill=BLACK)
                    _paste_scaled(frame, painter.block(painter.handle, _font("anton", 120), W - 80, last_yellow=False), W // 2, 690, 1.0)
                # teks karaoke
                for ch in chunks:
                    start = ch[0][0]
                    nxt = chunks[chunks.index(ch) + 1][0][0] if ch is not chunks[-1] else sc.seg["start"] + sc.seg["dur"]
                    if start - 0.05 <= t < nxt:
                        act = max([k for k, w in enumerate(ch) if w[0] <= t + 0.03] or [0])
                        layer = painter.caption([w[2] for w in ch], act)
                        cy = 1180 if sc.kind == "hook" else (1240 if sc.kind == "end" else (sc.box[3] + 120 if sc.box else 1300))
                        _paste_scaled(frame, layer, W // 2, min(cy, 1450), 0.86 + 0.14 * _ease_pop(min(1, (t - start) / 0.12)))
                        break
                # logo, progress bar, kredit foto
                frame.paste(painter.logo, (40, 70), painter.logo)
                d = ImageDraw.Draw(frame)
                d.rectangle([0, 0, W, 12], fill=(40, 40, 40))
                d.rectangle([0, 0, int(W * (frame_no + 1) / total), 12], fill=YELLOW)
                if sc.credit:  # kredit visual kecil di kanan atas (wajib untuk lisensi CC BY)
                    d.text((W - 36, 34), sc.credit[:70], font=painter.f_credit, anchor="ra", fill=(235, 235, 235),
                           stroke_width=2, stroke_fill=BLACK)
                if sc.kind == "hook" and i == min(sc.n - 1, 20):
                    thumb = frame.copy()
                proc.stdin.write(frame.tobytes())
                frame_no += 1
            prev_bg = last_bg
            sc.close()
        proc.stdin.close()
        err = proc.stderr.read().decode(errors="ignore")
        if proc.wait() != 0:
            raise RuntimeError(f"ffmpeg gagal: {err[-400:]}")
    finally:
        if proc.poll() is None:
            proc.kill()
        for sc in scenes:
            sc.close()
    (thumb or frame).save(out_dir / "sampul.jpg", quality=90)
    secs = total / FPS
    print(f"[reza] video {secs:.1f} dtk, {frame_no} frame, dirender {time.time() - t0:.0f} dtk → {video}")
    step("reels", f"Video {secs:.0f} dtk 1080×1920 dirender ({time.time() - t0:.0f} dtk)")
    return _finish(out_dir, work, {"video": video, "thumb": out_dir / "sampul.jpg", "seconds": secs,
                                   "thumb_ms": int(min(700, secs * 1000 / 2))})


def _finish(out_dir: Path, work: Path, res: dict) -> dict:
    shutil.rmtree(work, ignore_errors=True)
    secs = res["seconds"]
    covers = ROOT / "output" / "covers"
    covers.mkdir(parents=True, exist_ok=True)
    cname = f"reels_{datetime.now(TZ).strftime('%Y%m%d_%H%M%S')}.jpg"
    Image.open(out_dir / "sampul.jpg").convert("RGB").resize((540, 960)).save(covers / cname, quality=85)
    run_update(cover=f"covers/{cname}", seconds=round(secs))
    return res


def build_caption(script: dict, cfg: dict) -> str:
    tags = " ".join(dict.fromkeys((script.get("hashtags") or []) + ["#ManchesterUnited", "#MUFC", "#UnitedGo", "#fyp", "#reels"]))
    src = f"\n\n📰 Sumber: {script['source']}" if script.get("source") else ""
    link = (cfg.get("monetization") or {}).get("link_in_bio")
    cta = "\n🔗 Link penting ada di bio!" if link else ""
    cred = script.get("_credits") or []
    cred_txt = ("\n📷 Visual: " + "; ".join(cred)) if cred else ""
    return f"{script.get('caption', script.get('judul', '')).strip()}{cta}{src}{cred_txt}\n\n{tags}"[:2200]


# ---------------------------------------------------------------- 6. posting
class ReelsPublisher:
    def __init__(self):
        from office.meta_token import page_token
        self.token = page_token(os.getenv("META_PAGE_TOKEN"), os.getenv("META_PAGE_ID")) or None
        self.page = os.getenv("META_PAGE_ID")
        self.ig = os.getenv("META_IG_USER_ID")
        self.dry = not (self.token and self.page)

    def _post(self, url, **kw):
        kw.setdefault("data", {})["access_token"] = self.token
        r = requests.post(url, timeout=300, **kw)
        if not r.ok:
            raise RuntimeError(f"{url.split('?')[0][-60:]}: {r.status_code} {r.text[:300]}")
        return r.json()

    def _upload(self, url: str, video: Path):
        data = video.read_bytes()
        r = requests.post(url, data=data, timeout=600, headers={
            "Authorization": f"OAuth {self.token}", "offset": "0", "file_size": str(len(data))})
        if not r.ok:
            raise RuntimeError(f"upload video: {r.status_code} {r.text[:300]}")
        return r.json()

    def instagram(self, video: Path, caption: str, thumb_ms: int) -> str:
        c = self._post(f"{G}/{self.ig}/media", data={"media_type": "REELS", "upload_type": "resumable",
                                                     "caption": caption, "share_to_feed": "true", "thumb_offset": str(thumb_ms)})
        self._upload(c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/v21.0/{c['id']}", video)
        for _ in range(60):  # tunggu Instagram selesai memproses (maks ±10 menit)
            time.sleep(10)
            st = requests.get(f"{G}/{c['id']}", params={"fields": "status_code,status", "access_token": self.token}, timeout=60).json()
            if st.get("status_code") == "FINISHED":
                break
            if st.get("status_code") in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"Instagram menolak video: {st.get('status')}")
        mid = None
        for i in range(8):  # "Media belum siap" (9007) → tunggu lalu coba lagi
            try:
                mid = self._post(f"{G}/{self.ig}/media_publish", data={"creation_id": c["id"]})["id"]
                break
            except Exception as e:
                if i < 7 and any(k in str(e) for k in ("9007", "2207027", "not available", "not ready")):
                    print(f"[reza] Instagram belum siap, coba lagi ({i + 1}/8)…")
                    time.sleep(15)
                    continue
                raise
        try:
            return requests.get(f"{G}/{mid}", params={"fields": "permalink", "access_token": self.token}, timeout=60).json().get("permalink", mid)
        except Exception:
            return mid

    def facebook(self, video: Path, caption: str) -> str:
        s = self._post(f"{G}/{self.page}/video_reels", data={"upload_phase": "start"})
        self._upload(s.get("upload_url") or f"https://rupload.facebook.com/video-upload/v21.0/{s['video_id']}", video)
        self._post(f"{G}/{self.page}/video_reels", data={"upload_phase": "finish", "video_id": s["video_id"],
                                                         "video_state": "PUBLISHED", "description": caption})
        return f"https://www.facebook.com/reel/{s['video_id']}"

    def publish(self, video: Path, caption: str, thumb_ms: int) -> dict:
        res = {"instagram": None, "facebook": None, "dry_run": self.dry, "errors": []}
        if self.dry:
            return res
        if self.ig:
            try:
                res["instagram"] = self.instagram(video, caption, thumb_ms)
                print(f"[reza] IG Reels tayang: {res['instagram']}")
            except Exception as e:
                res["errors"].append(f"IG: {e}")
        try:
            res["facebook"] = self.facebook(video, caption)
            print(f"[reza] FB Reels tayang: {res['facebook']}")
        except Exception as e:
            res["errors"].append(f"FB: {e}")
        return res


# ---------------------------------------------------------------- 7. tugas
def _clean(t) -> str:
    t = re.sub(r"(access_token|key|token)=[^&\s'\"]+", r"\1=***", str(t))
    return re.sub(r"EAA[A-Za-z0-9]{20,}", "***", t)[:300]


def send_preview(video: Path, text: str):
    with open(video, "rb") as f:
        r = _tg("sendVideo", data={"caption": f"🎬 Reza:\n{text}"[:1000], "supports_streaming": "true"}, files={"video": f})
    if r is not None and not r.ok:
        say("Video terlalu besar untuk Telegram; unduh dari halaman Actions GitHub (hasil-reels).")


def make(cfg: dict, topic: str | None = None, mode: str | None = None, ke: int = 1) -> dict:
    rc = _cfg(cfg)
    mode = mode or rc["mode"]
    stamp = datetime.now(TZ).strftime("%Y%m%d_%H%M")
    run_start("Reels " + (FORMAT_KE[ke]["nama"] if ke in FORMAT_KE else "harian") + (f" · {topic}" if topic else ""))
    step("manager", f"Shift Reels {datetime.now(TZ):%H:%M} WIB" + (f" — topik: {topic}" if topic else "") + f" ({mode})")
    script = write_script(cfg, topic, ke)
    if not script:
        say("Belum ada berita MU baru untuk dibuat reels (atau AI sedang tidak tersedia).")
        run_save()
        return {}
    out = ROOT / "output" / "reels" / stamp
    vid = render(script, cfg, out)
    caption = build_caption(script, cfg)
    (out / "caption.txt").write_text(caption)
    st = _state()
    st.setdefault("used", []).append(script["news"]["title"][:80])
    if mode == "draft":
        shutil.rmtree(DRAFT, ignore_errors=True)
        DRAFT.mkdir(parents=True)
        shutil.copy(vid["video"], DRAFT / "reels.mp4")
        (DRAFT / "meta.json").write_text(json.dumps({"caption": caption, "thumb_ms": vid["thumb_ms"],
                                                     "judul": script.get("judul")}, ensure_ascii=False))
        send_preview(vid["video"], f"Draft reels: {script.get('judul')}\n\n{caption[:600]}")
        say('Balas "Reza, posting" untuk menayangkan, atau "Reza, batal".')
        res = {"draft": True}
        step("reels", "Draft dikirim ke Telegram, menunggu persetujuan")
        run_update(draft=True, dry_run=True)
    else:
        res = ReelsPublisher().publish(vid["video"], caption, vid["thumb_ms"])
        run_update(instagram=res.get("instagram"), facebook=res.get("facebook"), dry_run=res.get("dry_run"))
        _report(res, script.get("judul", ""), vid["video"])
        step("reels", "Mode draft: token Meta kosong" if res.get("dry_run") else "Tayang di Instagram & Facebook Reels")
    run_save()
    st.setdefault("log", []).append({"date": stamp, "judul": script.get("judul"), "detik": round(vid["seconds"]),
                                     **{k: v for k, v in res.items() if k != "errors"}})
    _save_state(st)
    return res


def _report(res: dict, judul: str, video: Path):
    if res.get("dry_run"):
        send_preview(video, f"(Token Meta kosong — belum diposting) {judul}")
        return
    links = "\n".join(f"{k.upper()}: {v}" for k, v in (("instagram", res.get("instagram")), ("facebook", res.get("facebook"))) if v)
    if links:
        say(f"Reels tayang ✅ {judul}\n{links}")
    for e in res.get("errors", []):
        say(f"Gagal sebagian: {_clean(e)}")
    if not links:
        raise RuntimeError("Reels gagal diposting: " + "; ".join(_clean(e) for e in res.get("errors", [])))


def publish_draft() -> dict:
    v, m = DRAFT / "reels.mp4", DRAFT / "meta.json"
    if not v.exists():
        say("Tidak ada draft reels yang menunggu.")
        return {}
    meta = json.loads(m.read_text())
    run_start("Reels: draft disetujui")
    run_update(title=meta.get("judul"))
    step("manager", f"Draft reels disetujui: {meta.get('judul', '')}")
    res = ReelsPublisher().publish(v, meta["caption"], meta.get("thumb_ms", 500))
    run_update(instagram=res.get("instagram"), facebook=res.get("facebook"), dry_run=res.get("dry_run"))
    _report(res, meta.get("judul", ""), v)
    step("reels", "Mode draft: token Meta kosong" if res.get("dry_run") else "Tayang di Instagram & Facebook Reels")
    run_save()
    if not res.get("dry_run"):
        shutil.rmtree(DRAFT, ignore_errors=True)
    return res


def cancel_draft():
    shutil.rmtree(DRAFT, ignore_errors=True)
    run_start("Reels: draft dibatalkan")
    step("reels", "Draft reels dibuang")
    run_save()
    say("Draft reels dibuang 🗑️")
