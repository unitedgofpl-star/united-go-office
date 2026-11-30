"""MEDIA BEBAS — gambar & video BERLISENSI BEBAS, Full HD, dan relevan untuk video Reels.

Hanya sumber yang boleh dipakai komersial dan diubah (dipotong/di-zoom), tanpa bayar royalti:
  • Wikimedia Commons  — foto pemain/pelatih/stadion (CC0, Public Domain, CC BY, CC BY-SA)
  • Openverse          — mesin pencari jutaan foto Creative Commons (Flickr, dll.), filter komersial+modifikasi
  • Pexels             — foto & VIDEO stok gratis (Lisensi Pexels: bebas pakai, tanpa royalti)  [PEXELS_API_KEY]
  • Pixabay            — VIDEO stok gratis (Lisensi Pixabay: bebas pakai, tanpa royalti)       [PIXABAY_API_KEY]
  • Wikimedia Commons  — VIDEO berlisensi bebas tentang tokoh/tempat (jarang, tapi sangat relevan)
  • Folder klip/       — video/foto MILIKMU sendiri, dipilih otomatis dari nama file (prioritas tertinggi)
TIDAK dipakai: foto kantor berita (BBC, Guardian, Getty, Reuters, dll.) dan foto resmi Premier League.

Mode lisensi (config.yaml → reels.lisensi):
  "standar" (bawaan) — CC0/PD + CC BY + CC BY-SA, nama fotografer & lisensi dicantumkan (wajib untuk CC BY).
  "ketat"            — hanya yang tidak butuh kredit sama sekali: CC0, Public Domain, Pexels, Pixabay.

Setiap foto tokoh dicek Gemini (gratis): "Apakah ini benar <nama>?" — kalau tidak, ditolak.
Setiap klip video stok juga dicek: harus sepak bola & cocok dengan suasana adegan (bukan basket/American football).
Resolusi minimal: sisi panjang ≥ 1600 px (foto) / tinggi ≥ 1080 px (video).
"""
import base64
import io
import os
import re
import unicodedata
from pathlib import Path

import time

import requests

UA = {"User-Agent": "UnitedGoReels/1.0 (fan media bot; github actions) python-requests"}
FREE_NOCREDIT = ("cc0", "pdm", "public domain", "pd-", "no restrictions")
MIN_PHOTO = 1600
STOP = set("the and of in on at for with from to a an fc manchester united man utd".split())


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", t)


def _tok(t: str) -> set[str]:
    return {w for w in _norm(t).split() if len(w) > 2 and w not in STOP}


def _strip(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


def vision_check(raw: bytes, mime: str, question: str) -> bool | None:
    """Gemini melihat gambar dan menjawab YA/TIDAK. None = tidak bisa dicek."""
    key = os.getenv("GEMINI_API_KEY")
    if not key or len(raw) > 6_000_000:
        return None
    body = {"contents": [{"parts": [{"inline_data": {"mime_type": mime, "data": base64.b64encode(raw).decode()}},
                                    {"text": question + "\nJawab hanya satu kata: YA atau TIDAK."}]}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": 5}}
    for model in ("gemini-flash-lite-latest", "gemini-flash-latest"):
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              headers={"x-goog-api-key": key.strip()}, json=body, timeout=40)
            if not r.ok:
                continue
            ans = "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"]).strip().upper()
            if ans.startswith(("YA", "YES")):
                return True
            if ans.startswith(("TIDAK", "NO")):
                return False
        except Exception as e:
            print(f"[media] cek AI gagal ({model}): {e}")
    return None


class FreeMedia:
    def __init__(self, cfg: dict, work: Path):
        rc = cfg.get("reels") or {}
        self.strict = str(rc.get("lisensi", "standar")).lower() == "ketat"
        self.work = work
        self.work.mkdir(parents=True, exist_ok=True)
        self.used: set[str] = set()
        self.credits: list[str] = []  # dikumpulkan untuk caption
        self.pexels = os.getenv("PEXELS_API_KEY")
        self.pixabay = os.getenv("PIXABAY_API_KEY")
        self.checks = 0

    # ---------------- unduh ----------------
    def _get_image(self, url: str) -> tuple[bytes, str] | None:
        if url in self.used:
            return None
        try:
            r = requests.get(url, headers=UA, timeout=60)
            ct = r.headers.get("content-type", "image/jpeg").split(";")[0]
            if r.ok and ct.startswith("image/") and "svg" not in ct and len(r.content) > 40_000:
                return r.content, ct
        except Exception as e:
            print(f"[media] unduh gagal: {e}")
        return None

    def _big_enough(self, raw: bytes) -> bool:
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(raw))
            return max(im.size) >= MIN_PHOTO and min(im.size) >= 900
        except Exception:
            return False

    def _accept(self, url: str, subject: str, text: str, credit: str, verify: bool) -> bytes | None:
        got = self._get_image(url)
        if not got or not self._big_enough(got[0]):
            return None
        if verify and self.checks < 24:
            self.checks += 1
            ok = vision_check(got[0], got[1], f"Foto untuk video berita sepak bola Manchester United. Isi adegan: \"{text[:200]}\". "
                                              f"Apakah foto ini benar-benar menampilkan {subject}?")
            if ok is False:
                print(f"[media] ditolak AI (bukan {subject}): {url[:80]}")
                self.used.add(url)
                return None
        self.used.add(url)
        if credit:
            self.credits.append(credit)
        return got[0]

    # ---------------- Wikimedia Commons ----------------
    def _commons(self, subject: str) -> list[dict]:
        out = []
        for q in (f'"{subject}" Manchester United', f'"{subject}"'):
            try:
                r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=25, params={
                    "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
                    "gsrsearch": f"{q} filetype:bitmap", "gsrlimit": 15, "prop": "imageinfo",
                    "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1920})
                pages = sorted((r.json().get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
            except Exception as e:
                print(f"[media] Commons gagal: {e}")
                pages = []
            for p in pages:
                ii = (p.get("imageinfo") or [{}])[0]
                if ii.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
                    continue
                if max(ii.get("width", 0), ii.get("height", 0)) < MIN_PHOTO:
                    continue
                meta = ii.get("extmetadata") or {}
                lic = _strip((meta.get("LicenseShortName") or {}).get("value", ""))
                if self.strict and not any(k in lic.lower() for k in FREE_NOCREDIT):
                    continue
                title = p.get("title", "").replace("File:", "")
                desc = _strip((meta.get("ImageDescription") or {}).get("value", ""))
                if not _tok(subject) <= _tok(title + " " + desc):
                    continue
                artist = _strip((meta.get("Artist") or {}).get("value", ""))[:40]
                url = ii.get("thumburl") if ii.get("width", 0) > 1920 else ii.get("url")
                score = 2 if "united" in _norm(title + " " + desc) else 0
                out.append({"url": url, "score": score, "credit": f"{artist or 'Wikimedia Commons'} · {lic} · Wikimedia Commons"})
            if out:
                break
        return sorted(out, key=lambda c: -c["score"])

    # ---------------- Openverse ----------------
    def _openverse(self, query: str, portrait: bool = False) -> list[dict]:
        params = {"q": query, "license_type": "commercial,modification", "page_size": 20, "mature": "false", "size": "large"}
        if self.strict:
            params = {**params, "license": "cc0,pdm"}
            params.pop("license_type")
        if portrait:
            params["aspect_ratio"] = "tall"
        try:
            r = requests.get("https://api.openverse.org/v1/images/", params=params, headers=UA, timeout=25)
            res = r.json().get("results", []) if r.ok else []
        except Exception as e:
            print(f"[media] Openverse gagal: {e}")
            res = []
        out = []
        for it in res:
            if max(it.get("width") or 0, it.get("height") or 0) and max(it.get("width") or 0, it.get("height") or 0) < MIN_PHOTO:
                continue
            lic = f"CC {str(it.get('license', '')).upper()} {it.get('license_version') or ''}".replace("CC CC0", "CC0").replace("CC PDM", "Public Domain").strip()
            out.append({"url": it.get("url"), "text": f"{it.get('title', '')} {' '.join(t.get('name', '') for t in it.get('tags') or [])}",
                        "credit": f"{(it.get('creator') or 'Openverse')[:40]} · {lic} · {it.get('source') or it.get('provider') or 'Openverse'}"})
        return out

    # ---------------- Pexels / Pixabay (stok) ----------------
    def _pexels_photos(self, query: str) -> list[dict]:
        if not self.pexels:
            return []
        try:
            r = requests.get("https://api.pexels.com/v1/search", headers={"Authorization": self.pexels, **UA}, timeout=25,
                             params={"query": query, "orientation": "portrait", "size": "large", "per_page": 15})
            return [{"url": p["src"].get("large2x") or p["src"]["original"], "text": p.get("alt", ""),
                     "credit": f"{p.get('photographer', 'Pexels')[:40]} · Pexels"} for p in r.json().get("photos", [])]
        except Exception as e:
            print(f"[media] Pexels foto gagal: {e}")
            return []

    def _download_video(self, url: str, name: str) -> Path | None:
        path = self.work / f"{name}.mp4"
        try:
            for wait in (0, 6, 15):  # Wikimedia kadang membatasi (429) → tunggu sebentar lalu coba lagi
                if wait:
                    time.sleep(wait)
                with requests.head(url, headers=UA, timeout=30, allow_redirects=True) as hr:
                    if hr.status_code != 429:
                        break
            with requests.get(url, headers=UA, timeout=180, stream=True) as r:
                r.raise_for_status()
                size = 0
                with open(path, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
                        size += len(chunk)
                        if size > 120_000_000:  # batas 120 MB
                            break
            return path if path.stat().st_size > 200_000 else None
        except Exception as e:
            print(f"[media] unduh video gagal: {e}")
            return None

    # ---------------- cek relevansi klip ----------------
    def _frame_of(self, clip: Path) -> bytes | None:
        """Ambil 1 frame dari tengah klip untuk dicek AI."""
        import subprocess
        from office.agents.reels import _ffmpeg  # pakai ffmpeg yang sama
        out = clip.with_suffix(".jpg")
        subprocess.run([_ffmpeg(), "-loglevel", "error", "-y", "-ss", "1.5", "-i", str(clip), "-frames:v", "1",
                        "-vf", "scale=720:-2", str(out)], capture_output=True)
        return out.read_bytes() if out.exists() else None

    def _clip_ok(self, clip: Path, query: str, text: str) -> bool:
        if self.checks >= 24:
            return True
        raw = self._frame_of(clip)
        if not raw:
            return True
        self.checks += 1
        ok = vision_check(raw, "image/jpeg",
                          f"Ini cuplikan untuk video Reels sepak bola (soccer) tentang Manchester United. "
                          f"Suasana yang dicari: \"{query}\". Isi adegan: \"{text[:180]}\". "
                          f"Apakah cuplikan ini cocok dan memang sepak bola/soccer (BUKAN basket, American football, rugby, atau olahraga lain)?")
        if ok is False:
            print(f"[media] klip ditolak AI (tidak cocok dengan '{query}')")
        return ok is not False

    @staticmethod
    def _soccer(query: str) -> str:
        """'football' di situs stok sering berarti American football → pakai 'soccer'."""
        q = re.sub(r"\bfootball\b", "soccer", query, flags=re.I)
        return q if re.search(r"soccer|stadium|fans|crowd|referee|goal", q, re.I) else f"soccer {q}"

    # ---------------- video ----------------
    def video(self, query: str, name: str, min_sec: float = 4.0, text: str = "") -> tuple[Path, str] | None:
        """Klip video stok FHD yang relevan (dicek AI). Pexels → Pixabay, maks 3 kandidat per sumber."""
        q = self._soccer(query)
        if self.pexels:
            try:
                r = requests.get("https://api.pexels.com/videos/search", headers={"Authorization": self.pexels, **UA},
                                 timeout=25, params={"query": q, "orientation": "portrait", "per_page": 15})
                tried = 0
                for v in r.json().get("videos", []):
                    if tried >= 3 or v.get("duration", 0) < min_sec or f"pexels-{v.get('id')}" in self.used:
                        continue
                    files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and (f.get("height") or 0) >= 1080]
                    files.sort(key=lambda f: abs((f.get("height") or 0) - 1920))  # paling dekat 1080x1920
                    if not files:
                        continue
                    tried += 1
                    self.used.add(f"pexels-{v.get('id')}")
                    p = self._download_video(files[0]["link"], f"{name}_{tried}")
                    if p and self._clip_ok(p, q, text):
                        credit = f"{(v.get('user') or {}).get('name', 'Pexels')[:40]} · Pexels"
                        self.credits.append(credit)
                        return p, credit
            except Exception as e:
                print(f"[media] Pexels video gagal: {e}")
        if self.pixabay:
            try:
                r = requests.get("https://pixabay.com/api/videos/", timeout=25,
                                 params={"key": self.pixabay, "q": q[:90], "per_page": 20, "safesearch": "true"})
                tried = 0
                for h in r.json().get("hits", []):
                    if tried >= 3 or h.get("duration", 0) < min_sec or f"pixabay-{h.get('id')}" in self.used:
                        continue
                    vids = [v for v in (h.get("videos") or {}).values() if (v.get("height") or 0) >= 1080 and v.get("url")]
                    vids.sort(key=lambda v: v.get("height", 0))
                    if not vids:
                        continue
                    tried += 1
                    self.used.add(f"pixabay-{h.get('id')}")
                    p = self._download_video(vids[0]["url"], f"{name}_px{tried}")
                    if p and self._clip_ok(p, q, text):
                        credit = f"{h.get('user', 'Pixabay')[:40]} · Pixabay"
                        self.credits.append(credit)
                        return p, credit
            except Exception as e:
                print(f"[media] Pixabay video gagal: {e}")
        return None

    def commons_video(self, subject: str, name: str, text: str = "") -> tuple[Path, str] | None:
        """Video berlisensi bebas tentang tokoh/tempat dari Wikimedia Commons (biasanya .webm)."""
        if not subject:
            return None
        try:
            r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=25, params={
                "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
                "gsrsearch": f'"{subject}" filetype:video', "gsrlimit": 10, "prop": "videoinfo",
                "viprop": "url|size|mime|extmetadata|derivatives"})
            pages = sorted((r.json().get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        except Exception as e:
            print(f"[media] Commons video gagal: {e}")
            return None
        for p in pages[:5]:
            vi = (p.get("videoinfo") or [{}])[0]
            meta = vi.get("extmetadata") or {}
            title = p.get("title", "").replace("File:", "")
            desc = _strip((meta.get("ImageDescription") or {}).get("value", ""))
            if not _tok(subject) <= _tok(title + " " + desc):
                continue
            lic = _strip((meta.get("LicenseShortName") or {}).get("value", ""))
            if self.strict and not any(k in lic.lower() for k in FREE_NOCREDIT):
                continue
            # pilih versi ≥720p terkecil (transcode webm), kalau tidak ada pakai file asli
            ders = [d for d in vi.get("derivatives") or [] if (d.get("height") or 0) >= 720 and d.get("src")]
            ders.sort(key=lambda d: d.get("height", 0))
            src = ders[0]["src"] if ders else vi.get("url")
            if not src or (vi.get("height") or 0) and (vi.get("height") or 0) < 720:
                continue
            path = self._download_video(src, name)
            if path and self._clip_ok(path, subject, text):
                artist = _strip((meta.get("Artist") or {}).get("value", ""))[:40]
                credit = f"{artist or 'Wikimedia Commons'} · {lic} · Wikimedia Commons"
                self.credits.append(credit)
                return path, credit
        return None

    # ---------------- perpustakaan milik sendiri ----------------
    def library(self, root: Path, subject: str, broll: str) -> dict | None:
        """File di folder klip/ (video/foto MILIKMU sendiri), dicocokkan dari nama file.
        Contoh nama: bruno-fernandes-latihan.mp4, old-trafford-malam.jpg, suporter-mu.mp4"""
        folder = root / "klip"
        if not folder.exists():
            return None
        want = [t for t in (_tok(subject), _tok(broll)) if t]
        best = None
        for f in sorted(folder.iterdir()):
            if f.suffix.lower() not in (".mp4", ".mov", ".webm", ".jpg", ".jpeg", ".png") or str(f) in self.used:
                continue
            ft = _tok(f.stem.replace("-", " ").replace("_", " "))
            for rank, need in enumerate(want):
                # tokoh: semua kata nama harus ada; suasana: cukup separuh kata cocok
                hit = need <= ft if rank == 0 and subject else len(need & ft) >= max(1, len(need) // 2)
                if hit and (best is None or rank < best[0]):
                    best = (rank, f)
        if not best:
            return None
        f = best[1]
        self.used.add(str(f))
        credit = os.getenv("LIBRARY_CREDIT", "")
        kind = "clip" if f.suffix.lower() in (".mp4", ".mov", ".webm") else "photo"
        print(f"[media] pakai klip milik sendiri: {f.name}")
        return {"type": kind, "path": f, "credit": credit, "src": f"klip sendiri '{f.name}'"}

    # ---------------- API utama ----------------
    def photo_of(self, subject: str, text: str) -> tuple[bytes, str] | None:
        """Foto tokoh/tempat tertentu (wajib relevan): Commons → Openverse, dicek AI."""
        if not subject:
            return None
        for c in self._commons(subject)[:6]:
            raw = self._accept(c["url"], subject, text, c["credit"], verify=True)
            if raw:
                return raw, c["credit"]
        need = _tok(subject)
        for c in self._openverse(subject)[:10]:
            if need and not need <= _tok(c["text"]):
                continue
            raw = self._accept(c["url"], subject, text, c["credit"], verify=True)
            if raw:
                return raw, c["credit"]
        return None

    def topic_photo(self, query: str, text: str) -> tuple[bytes, str] | None:
        """Foto pendukung slide (tempat/suasana/benda) yang DICEK AI cocok dengan isi slide. Untuk slide tanpa foto orang."""
        for c in self._openverse(query)[:8] + self._pexels_photos(query)[:6]:
            raw = self._accept(c["url"], query, text, c["credit"], verify=True)
            if raw:
                return raw, c["credit"]
        return None

    def atmosphere(self, query: str, text: str) -> tuple[bytes, str] | None:
        """Foto suasana (stadion, suporter, bola) yang cocok dengan isi adegan."""
        for c in self._pexels_photos(query)[:8] + self._openverse(query, portrait=True)[:8]:
            raw = self._accept(c["url"], query, text, c["credit"], verify=False)
            if raw:
                return raw, c["credit"]
        return None
