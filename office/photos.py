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

    def _add(self, url, text, credit, boost=0, og=False):
        if any(_key(c["url"]) == _key(url) for c in self.cands):
            return
        self.cands.append({"url": url, "text": text, "tok": tokens(text), "credit": credit, "boost": boost, "og": og})

    # ---------- unduh + cek belum dipakai ----------
    def _fetch(self, url: str, min_bytes: int = 15000) -> tuple[bytes, str] | None:
        if _key(url) in self.used_keys:
            return None
        try:
            r = requests.get(url, headers=H, timeout=30)
            ct = r.headers.get("content-type", "image/jpeg").split(";")[0]
            if not r.ok or not ct.startswith("image/") or "svg" in ct or len(r.content) < min_bytes:
                return None
        except Exception:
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
        return self._use(url, *got) if got else None

    def _verified(self, url: str, subject: str, slide_text: str, strict: bool) -> str | None:
        """Unduh lalu minta Gemini memastikan foto memang menampilkan subjek.
        strict=True: kalau AI tidak bisa mengecek, foto DITOLAK (sumber kurang terpercaya)."""
        if self._checks >= 18:  # batas hemat kuota per postingan
            return None if strict else self._take(url)
        got = self._fetch(url)
        if not got:
            return None
        self._checks += 1
        q = (f"Ini foto untuk slide berita sepak bola Manchester United. Isi slide: \"{slide_text[:200]}\". "
             f"Apakah foto ini benar-benar menampilkan {subject}" + (" atau sangat jelas berkaitan dengan isi slide itu?" if not strict else "?"))
        ok = llm.vision_check(got[0], got[1], q)
        if ok or (ok is None and not strict):
            return self._use(url, *got)
        if ok is False:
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
    def _player(self, subject: str) -> str | None:
        st = tokens(subject)
        for p in sorted(self.players, key=lambda p: -p.get("owned", 0)):
            if p.get("code") and tokens(p["name"]) and tokens(p["name"]) <= st:
                from office.cover_ai import player_photo
                return player_photo(p["code"])
        return None

    # ---------- API utama ----------
    def cover(self) -> tuple[str, str] | None:
        """Foto utama artikel (og:image) untuk cover."""
        for c in sorted(self.cands, key=lambda c: (not c["og"], -c["boost"])):
            uri = self._take(c["url"])
            if uri:
                return uri, c["credit"]
        return None

    def pick(self, subject: str, slide_text: str) -> tuple[str, str, str] | None:
        """Kembalikan (data_uri, 'photo'|'player', kredit), atau None bila tidak ada foto yang benar-benar cocok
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
                if uri:
                    return uri, "photo", c["credit"]
            # 2) foto resmi pemain (pasti orangnya)
            uri = self._player(subject)
            if uri:
                return uri, "player", "Foto: Premier League"
            # 3) Wikimedia Commons — wajib lolos cek AI
            for c in self._commons(subject)[:4]:
                uri = self._verified(c["url"], subject, slide_text, strict=True)
                if uri:
                    return uri, "photo", c["credit"]
        # 4) foto lain dari ARTIKEL UTAMA (berita yang sama) yang dinilai AI cocok dengan isi slide
        for c in [c for c in self.cands if c["boost"] >= 2]:
            uri = self._verified(c["url"], subject or "isi slide ini", slide_text, strict=True)
            if uri:
                return uri, "photo", c["credit"]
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


def guess_subject(text: str) -> str:
    """Cadangan bila AI tidak menulis subjek: ambil rangkaian kata berhuruf kapital pertama."""
    m = re.findall(r"(?:[A-Z][\w'\-]+(?:\s+[A-Z][\w'\-]+)*)", text or "")
    m = [x for x in m if norm(x).strip() not in STOP and len(x) > 3 and x.upper() != x]
    return m[0] if m else ""
