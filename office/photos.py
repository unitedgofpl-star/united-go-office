"""PENCARI FOTO — memilih foto BERBEDA dan RELEVAN untuk tiap slide berita.

Untuk setiap slide, Writer menulis subjek foto (mis. "Lisandro Martinez", "Old Trafford").
Pencari foto lalu mencoba berurutan:
  1. Foto di artikel utama + artikel terkait yang keterangannya (alt/caption) menyebut subjek itu
  2. Wikimedia Commons — foto berlisensi bebas tentang subjek itu (kredit fotografer dicantumkan)
  3. Foto pemain dari situs Premier League (kalau subjeknya pemain liga)
  4. Foto artikel lain yang belum terpakai
Satu foto tidak pernah dipakai dua kali (dicek nama file + kemiripan gambar).
"""
import base64
import io
import re
import unicodedata

import requests

from office import llm

H = {"User-Agent": "UnitedGoBot/1.0 (fan account; contact via instagram @unitedgo.id) python-requests"}
STOP = set("the a an and of to in on for with at from by is was are be as it its his her their this that after before over into "
           "yang dan di ke dari untuk dengan pada ini itu akan karena jadi bisa sudah masih juga lebih atau tidak ada mu man "
           "united manchester".split())


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", t)


def tokens(t: str) -> set[str]:
    return {w for w in norm(t).split() if len(w) > 2 and w not in STOP}


def _ahash(raw: bytes) -> int | None:
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(raw)).convert("L").resize((8, 8))
        px = list(im.getdata())
        avg = sum(px) / 64
        return sum(1 << i for i, p in enumerate(px) if p > avg)
    except Exception:
        return None


def _key(url: str) -> str:
    """Nama file tanpa ukuran — foto yang sama dengan resolusi berbeda dianggap sama."""
    base = url.split("?")[0].rstrip("/").rsplit("/", 1)[-1]
    return re.sub(r"^\d+px-", "", base).lower()


class PhotoPicker:
    def __init__(self, main_url: str | None, related: list[dict] | None = None, players: list[dict] | None = None):
        self.cands: list[dict] = []  # {url, text, credit}
        self.used_keys: set[str] = set()
        self.used_hash: list[int] = []
        self.players = players or []
        self._commons_cache: dict = {}
        self._checks = 0
        self._qchecks = 0
        self.last_focal = None
        self.last_person = True
        if main_url:
            self._scan(main_url, boost=2)
        for n in (related or [])[:3]:
            self._scan(n["link"], title=n.get("title", ""), boost=0)
        print(f"[foto] {len(self.cands)} kandidat foto dari artikel")

    # ---------- sumber 1: artikel ----------
    def _scan(self, url: str, title: str = "", boost: int = 0):
        try:
            from bs4 import BeautifulSoup
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124"}, timeout=20)
            soup = BeautifulSoup(r.text, "html.parser")
        except Exception as e:
            print(f"[foto] artikel {url[:60]} gagal: {e}")
            return
        src = url.split("/")[2].replace("www.", "").replace("feeds.", "")
        credit = "Foto: " + {"bbc.co.uk": "BBC Sport", "bbc.com": "BBC Sport", "theguardian.com": "The Guardian",
                             "manutd.com": "Manchester United"}.get(src, src)
        page_title = title or (soup.title.get_text() if soup.title else "")
        og = soup.find("meta", property="og:image")
        if og and og.get("content"):
            desc = soup.find("meta", property="og:description")
            self._add(og["content"], page_title + " " + (desc.get("content", "") if desc else ""), credit, boost + 1, og=True)
        for img in soup.find_all("img"):
            u = img.get("src") or img.get("data-src") or ""
            if img.get("srcset"):
                parts = [x.strip().split(" ") for x in img["srcset"].split(",") if x.strip()]
                best = max(parts, key=lambda x: int(x[1][:-1]) if len(x) > 1 and x[1].endswith("w") and x[1][:-1].isdigit() else 0)
                u = best[0]
            if not u.startswith("http") or re.search(r"logo|icon|avatar|sprite|\.svg|placeholder|badge|crest", u, re.I):
                continue
            fig = img.find_parent("figure")
            cap = fig.get_text(" ") if fig else ""
            self._add(u, f"{img.get('alt', '')} {cap}", credit, boost)

    def extend(self, items: list[dict], limit: int = 3):
        """Tambah kandidat foto dari artikel media olahraga lain (mis. berita lain tentang tokoh yang sama)."""
        done = getattr(self, "_scanned", set())
        self._scanned = done
        n = 0
        for it in items:
            u = it.get("link")
            if not u or u in done:
                continue
            done.add(u)
            self._scan(u, title=it.get("title", ""), boost=0)
            n += 1
            if n >= limit:
                break

    def _add(self, url, text, credit, boost=0, og=False):
        url = _hires(url)
        if any(_key(c["url"]) == _key(url) for c in self.cands):
            return
        self.cands.append({"url": url, "text": text, "tok": tokens(text), "credit": credit, "boost": boost, "og": og})

    # ---------- unduh + cek belum dipakai ----------
    def _fetch(self, url: str, min_bytes: int = 15000) -> tuple[bytes, str] | None:
        if _key(url) in self.used_keys:
            return None
        r = None
        for u in [url] + ([_ORIG[url]] if url in _ORIG else []):  # versi Full HD dulu, kalau gagal pakai ukuran asli
            try:
                r = requests.get(u, headers=H, timeout=30)
                ct = r.headers.get("content-type", "image/jpeg").split(";")[0]
                if r.ok and ct.startswith("image/") and "svg" not in ct and len(r.content) >= min_bytes:
                    break
            except Exception:
                pass
            r = None
        if r is None:
            return None
        h = _ahash(r.content)
        if h is not None and any(bin(h ^ x).count("1") <= 6 for x in self.used_hash):
            self.used_keys.add(_key(url))
            return None
        return r.content, ct

    def _use(self, url: str, raw: bytes, ct: str) -> str:
        self.used_keys.add(_key(url))
        h = _ahash(raw)
        if h is not None:
            self.used_hash.append(h)
        return f"data:{ct};base64,{base64.b64encode(raw).decode()}"

    def _take(self, url: str, min_bytes: int = 15000) -> str | None:
        got = self._fetch(url, min_bytes)
        return self._accept(url, got) if got else None

    def _accept(self, url: str, got: tuple, need_person: bool = False) -> str | None:
        """Gerbang kualitas: resolusi cukup, bukan screenshot, WAJAH TIDAK TERPOTONG.
        Menyimpan titik wajah (x, y, atas) di self.last_focal untuk penempatan foto."""
        raw, ct = got
        self.last_focal = None
        try:
            from PIL import Image
            w, h = Image.open(io.BytesIO(raw)).size
        except Exception:
            return None
        if max(w, h) < 1000:  # minimal mendekati Full HD (foto kecil terlihat pecah)
            print(f"[foto] ditolak: resolusi kecil {w}x{h} — {url[:60]}")
            self.used_keys.add(_key(url))
            return None
        q = None
        if self._qchecks < 30:
            self._qchecks += 1
            q = cover_quality(raw, ct)
        if q and (q.get("layak") is False or (need_person and q.get("orang") is False)):
            print(f"[foto] ditolak kualitas: {str(q.get('alasan', ''))[:80]} — {url[:60]}")
            self.used_keys.add(_key(url))
            return None
        if q:
            self.last_focal = (q["x"], q["y"], q["atas"])
            self.last_person = q.get("orang") is True
        else:
            self.last_person = None  # belum dicek → dianggap belum pasti ada orangnya
        return self._use(url, raw, ct)

    def _verified(self, url: str, subject: str, slide_text: str, strict: bool) -> str | None:
        """Unduh lalu minta Gemini memastikan foto memang menampilkan subjek.
        strict=True: kalau AI tidak bisa mengecek, foto DITOLAK (sumber kurang terpercaya)."""
        if self._checks >= 18:  # batas hemat kuota per postingan
            return None if strict else self._take(url)
        fails = getattr(self, "_fails", {})
        self._fails = fails
        if fails.get(subject, 0) >= 4:  # sudah 4x salah orang → berhenti mencari subjek ini (hemat kuota AI)
            return None
        got = self._fetch(url)
        if not got:
            return None
        self._checks += 1
        if _is_person(subject):
            ok = identity_ok(got[0], got[1], subject)
        else:
            q = (f"Ini foto untuk slide berita sepak bola Manchester United. Isi slide: \"{slide_text[:200]}\". "
                 f"Apakah foto ini benar-benar menampilkan {subject}" + (" atau sangat jelas berkaitan dengan isi slide itu?" if not strict else "?"))
            ok = llm.vision_check(got[0], got[1], q)
        if ok or (ok is None and not strict):
            return self._accept(url, got)
        if ok is False:
            self._fails[subject] = self._fails.get(subject, 0) + 1
            print(f"[foto] ditolak AI (bukan {subject}): {url[:70]}")
            self.used_keys.add(_key(url))
        return None

    # ---------- sumber 2: Wikimedia Commons ----------
    def _commons(self, subject: str) -> list[dict]:
        if subject in self._commons_cache:
            return self._commons_cache[subject]
        out = []
        for q in (f'"{subject}"', subject):
            try:
                r = requests.get("https://commons.wikimedia.org/w/api.php", headers=H, timeout=20, params={
                    "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
                    "gsrsearch": f"{q} filetype:bitmap", "gsrlimit": 12, "prop": "imageinfo",
                    "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1280})
                pages = sorted((r.json().get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
            except Exception as e:
                print(f"[foto] Commons gagal: {e}")
                pages = []
            for p in pages:
                ii = (p.get("imageinfo") or [{}])[0]
                if ii.get("mime") not in ("image/jpeg", "image/png", "image/webp") or ii.get("width", 0) < 700:
                    continue
                meta = ii.get("extmetadata") or {}
                artist = re.sub(r"<[^>]+>", "", (meta.get("Artist") or {}).get("value", "")).strip()[:40]
                lic = (meta.get("LicenseShortName") or {}).get("value", "")
                title = p.get("title", "")
                # pastikan memang tentang subjek (nama muncul di judul/deskripsi file)
                desc = re.sub(r"<[^>]+>", " ", (meta.get("ImageDescription") or {}).get("value", ""))
                if not tokens(subject) or not tokens(subject) <= tokens(title + " " + desc):
                    continue
                out.append({"url": ii.get("thumburl") or ii["url"],
                            "credit": "Foto: Wikimedia Commons" + (f" · {artist}" if artist else "") + (f" · {lic}" if lic else "")})
            if out:
                break
        self._commons_cache[subject] = out
        return out

    # ---------- sumber 3: foto pemain PL ----------
    def player(self, subject: str) -> str | None:
        return self._player(subject)

    def _player(self, subject: str) -> str | None:
        # SEMUA kata nama subjek harus ada di nama lengkap pemain (Bruno Fernandes ≠ Bruno Guimarães)
        st = tokens(subject)
        if not st:
            return None
        for p in sorted(self.players, key=lambda p: -p.get("owned", 0)):
            full = tokens(p.get("full") or "") | tokens(p["name"])
            if p.get("code") and st <= full and _key_tokens(subject) <= full:
                from office.cover_ai import player_photo
                return player_photo(p["code"])
        return None

    # ---------- API utama ----------
    def cover(self, subject: str = "") -> tuple[str, str, tuple] | None:
        """Foto cover: foto berita BERSIH yang menampilkan ORANG dengan wajah utuh (bukan screenshot,
        tanpa teks besar), resolusi cukup, plus titik fokus wajah agar tidak terpotong.
        Kalau foto artikel tidak ada orangnya, cari foto subjek berita (pemain/pelatih) dari sumber lain."""
        tried, backup = 0, None
        for c in sorted(self.cands, key=lambda c: (not c["og"], -c["boost"])):
            if tried >= 6:
                break
            got = self._fetch(c["url"], 30000)
            if not got:
                continue
            tried += 1
            try:
                from PIL import Image
                w, h = Image.open(io.BytesIO(got[0])).size
            except Exception:
                continue
            if max(w, h) < 1200:
                print(f"[foto] cover ditolak: resolusi kecil {w}x{h}")
                self.used_keys.add(_key(c["url"]))
                continue
            q = cover_quality(got[0], got[1])
            if q and q.get("layak") is False:
                print(f"[foto] cover ditolak AI: {str(q.get('alasan', ''))[:80]}")
                self.used_keys.add(_key(c["url"]))
                continue
            focal = (q["x"], q["y"], q["atas"]) if q else (50, 30, 15)
            if q and q.get("orang") is False:
                continue  # cover wajib ada orangnya
            # orangnya harus BENAR subjek berita (bukan pemain lain bernama mirip / klub lain)
            if _is_person(subject) and not (_key_tokens(subject) <= c["tok"]):
                if identity_ok(got[0], got[1], subject) is not True:
                    print(f"[foto] cover ditolak: bukan {subject}")
                    self.used_keys.add(_key(c["url"]))
                    continue
            return self._use(c["url"], *got), c["credit"], focal, "photo"
        # tidak ada foto artikel yang menampilkan orang → foto subjek berita
        if subject:
            got = self.pick(subject, subject, need_person=True)
            if got:
                print(f"[foto] cover memakai foto subjek '{subject}' ({got[1]})")
                return got[0], got[2], got[3] or (50, 30, 15), got[1]
        return None  # tanpa foto orang yang benar → poster tipografi (lebih baik daripada orang yang salah)

    def pick(self, subject: str, slide_text: str, need_person: bool = False, prefer_photo: bool = False) -> tuple | None:
        """Kembalikan (data_uri, 'photo'|'player', kredit, focal), atau None bila tidak ada foto yang benar-benar cocok
        (slide lalu memakai desain tanpa foto — lebih baik daripada foto yang salah)."""
        st, ht = tokens(subject), tokens(slide_text)
        key = _key_tokens(subject)
        if key:
            # 1) foto artikel yang KETERANGANNYA menyebut nama subjek (nama belakang / nama tempat lengkap)
            matches = sorted(((3 * len(st & c["tok"]) + len(ht & c["tok"]) + c["boost"], i) for i, c in enumerate(self.cands)
                              if key <= c["tok"]), reverse=True)
            for _, i in matches:
                c = self.cands[i]
                # artikel utama: keterangan terpercaya; artikel lain: dicek AI dulu
                trusted = c["boost"] >= 2 and st <= c["tok"]  # artikel utama + nama lengkap di keterangan
                uri = self._take(c["url"]) if trusted else self._verified(c["url"], subject, slide_text, strict=False)
                if uri and need_person and not self.last_person:
                    uri = None
                if uri:
                    return uri, "photo", c["credit"], self.last_focal
            # 2) foto resmi pemain (pasti orangnya) — untuk video dilewati dulu: foto asli lebih hidup dari potongan foto profil
            uri = None if prefer_photo else self._player(subject)
            if uri:
                return uri, "player", "Foto: Premier League", None
            # 3) Wikimedia Commons — wajib lolos cek AI
            for c in self._commons(subject)[:4]:
                uri = self._verified(c["url"], subject, slide_text, strict=True)
                if uri and (self.last_person or not need_person):
                    return uri, "photo", c["credit"], self.last_focal
        # 4) foto lain dari ARTIKEL UTAMA (berita yang sama) yang dinilai AI cocok dengan isi slide
        for c in [c for c in self.cands if c["boost"] >= 2]:
            uri = self._verified(c["url"], subject or "isi slide ini", slide_text, strict=True)
            if uri and (self.last_person or not need_person):
                return uri, "photo", c["credit"], self.last_focal
        return None


def _key_tokens(subject: str) -> set[str]:
    """Kata kunci wajib: nama belakang untuk orang (Lisandro Martinez → martinez),
    semua kata untuk tempat/klub (Old Trafford → old, trafford)."""
    words = [w for w in norm(subject).split() if len(w) > 2]
    if not words:
        return set()
    if len(words) >= 2 and words[0] in {"old", "carrington", "etihad", "anfield"}:
        return set(words)
    return {words[-1]} if len(words) >= 2 and words[-1] not in STOP else set(words) - STOP


def cover_quality(raw: bytes, mime: str) -> dict | None:
    """Gemini menilai kelayakan foto cover + letak wajah/subjek utama (persen). None = tidak bisa dicek."""
    import json
    import os
    key = os.getenv("GEMINI_API_KEY")
    if not key or len(raw) > 6_000_000:
        return None
    q = ("Nilai foto ini untuk poster Instagram berita sepak bola. Balas JSON: "
         '{"layak": true/false, "orang": true/false, "terpotong": true/false, "x": 0-100, "y": 0-100, "atas": 0-100, "alasan": "singkat"}. '
         "layak=false bila: tangkapan layar video/podcast/siaran/panggilan video, ada bingkai atau gambar-di-dalam-gambar, "
         "ada teks/grafis/logo besar yang menempel, buram/pecah/kualitas rendah, kolase, atau subjek tidak jelas. "
         "orang = ada orang utama yang wajahnya terlihat jelas dan cukup besar. "
         "terpotong = wajah/kepala orang utama terpotong tepi foto (dahi, mata, atau dagu hilang). "
         "x,y = posisi (persen dari kiri dan atas) tengah WAJAH orang utama, atau pusat subjek bila tidak ada orang. "
         "atas = posisi (persen dari atas) puncak kepala orang utama.")
    body = {"contents": [{"parts": [{"inline_data": {"mime_type": mime, "data": base64.b64encode(raw).decode()}}, {"text": q}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "maxOutputTokens": 120}}
    for model in ("gemini-flash-lite-latest", "gemini-flash-latest"):
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              headers={"x-goog-api-key": key.strip()}, json=body, timeout=40)
            if not r.ok:
                continue
            txt = "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"])
            d = json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
            d["x"] = min(100, max(0, float(d.get("x", 50))))
            d["y"] = min(100, max(0, float(d.get("y", 30))))
            d["atas"] = min(d["y"], max(0, float(d.get("atas", max(0, d["y"] - 12)))))
            if d.get("terpotong") is True:
                d["layak"] = False
                d["alasan"] = "wajah terpotong di foto asli. " + str(d.get("alasan", ""))
            return d
        except Exception as e:
            print(f"[foto] cek cover gagal ({model}): {e}")
    return None


_ORIG: dict = {}


def _hires(u: str) -> str:
    """Minta versi resolusi tinggi (Full HD) dari CDN media olahraga yang umum."""
    orig = u
    try:
        u = re.sub(r"/ALTERNATES/s\d+/", "/ALTERNATES/s1200/", u)  # Manchester Evening News / Reach
        u = re.sub(r"(ichef\.bbci\.co\.uk/(?:news|ace/standard|ace/ws|images/ic)/)\d{2,4}(x\d{2,4})?/", r"\g<1>1536/", u)
        u = re.sub(r"(365dm\.com/.+?/)\d{3,4}x\d{3,4}/", r"\g<1>1600x900/", u)  # Sky Sports
        u = re.sub(r"([?&](?:width|w))=\d{2,4}", r"\1=2048", u)
        u = re.sub(r"([?&](?:height|h))=\d{2,4}", r"\1=0", u) if re.search(r"[?&](?:width|w)=2048", u) else u
        u = re.sub(r"/(?:thumb|small|medium)/", "/large/", u) if "reachimg" in u or "independent" in u else u
    except Exception:
        pass
    if u != orig:
        _ORIG[u] = orig
    return u


NOT_PERSON = {"old", "trafford", "carrington", "stadium", "stadion", "manchester", "united", "fans", "suporter", "isi", "slide"}


def _is_person(subject: str) -> bool:
    """Nama orang = 2-4 kata berhuruf kapital (Bruno Fernandes), bukan kata kunci foto ('football injury treatment')."""
    w = tokens(subject)
    words = [x for x in re.split(r"\s+", (subject or "").strip()) if x]
    return bool(w) and not (w & NOT_PERSON) and 1 <= len(words) <= 4 and all(x[:1].isupper() for x in words)


def identity_ok(raw: bytes, mime: str, subject: str) -> bool | None:
    """Pastikan orang di foto BENAR-BENAR subjek (bukan pemain lain dengan nama depan sama, bukan klub lain).
    True = yakin cocok · False = bukan · None = tidak bisa dicek."""
    import json
    import os
    key = os.getenv("GEMINI_API_KEY")
    if not key or len(raw) > 6_000_000:
        return None
    q = (f"Apakah orang utama di foto ini adalah {subject} (pesepak bola / pelatih)? "
         "Hati-hati dengan pemain lain yang nama depannya sama (contoh: Bruno Fernandes dari Manchester United "
         "BERBEDA dengan Bruno Guimarães dari Newcastle). Perhatikan wajah, nama/nomor di jersey, dan klub dari warna jersey. "
         'Balas JSON: {"cocok": true/false, "yakin": 0-100, "siapa": "tebakanmu siapa orangnya", "jersey": "klub di jersey atau tidak terlihat"}. '
         "cocok=true HANYA bila kamu yakin itu orangnya.")
    body = {"contents": [{"parts": [{"inline_data": {"mime_type": mime, "data": base64.b64encode(raw).decode()}}, {"text": q}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "maxOutputTokens": 120}}
    for model in ("gemini-flash-latest", "gemini-flash-lite-latest", "gemini-2.5-flash"):
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              headers={"x-goog-api-key": key.strip()}, json=body, timeout=40)
            if not r.ok:
                continue
            txt = "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"])
            d = json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
            siapa = str(d.get("siapa", ""))
            ok = bool(d.get("cocok")) and float(d.get("yakin", 0) or 0) >= 60
            # tebakan nama berbeda (nama belakang tidak sama) → tolak
            if ok and siapa and tokens(siapa) and not (_key_tokens(subject) & tokens(siapa)):
                ok = False
            print(f"[foto] cek identitas '{subject}': {'COCOK' if ok else 'BUKAN'} (AI: {siapa[:40]}, jersey {str(d.get('jersey', ''))[:25]})")
            return ok
        except Exception as e:
            print(f"[foto] cek identitas gagal ({model}): {e}")
    return None


def guess_subject(text: str) -> str:
    """Cadangan bila AI tidak menulis subjek: ambil rangkaian kata berhuruf kapital pertama."""
    m = re.findall(r"(?:[A-Z][\w'\-]+(?:\s+[A-Z][\w'\-]+)*)", text or "")
    m = [x for x in m if norm(x).strip() not in STOP and len(x) > 3 and x.upper() != x]
    return m[0] if m else ""
