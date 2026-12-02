"""DESIGNER — Agen Desain Grafis (Bima).
Merender naskah jadi carousel JPEG 1080x1350 (rasio 4:5).

Slide 1 = POSTER bergaya United Go (templates/poster.html), 3 layout:
  • potong    — foto pemain dipotong otomatis (rembg) + latar stadion + judul besar
  • foto      — foto/gambar penuh + gradasi + judul besar
  • tipografi — tanpa foto: latar stadion, sinar lampu, judul raksasa
Warna berganti otomatis (merah, biru, hitam-emas, hijau) supaya feed tidak monoton.
Slide berikutnya = isi (templates/slide.html) memakai warna tema yang sama.
"""
import base64
import re
import io
import html
import random
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from playwright.sync_api import sync_playwright

from office.agents.fut_card import FUT_CSS

ROOT = Path(__file__).resolve().parents[2]
FONTS = ROOT / "templates" / "fonts"

THEMES = {
    "merah":      {"base": "#14020a", "primary": "#DA291C", "accent": "#FBE122", "shadow": "#000000"},
    "biru":       {"base": "#030b2e", "primary": "#1d4ed8", "accent": "#FBE122", "shadow": "#DA291C"},
    "hitam_emas": {"base": "#0a0a0c", "primary": "#b8901e", "accent": "#ffd54a", "shadow": "#7a0a0a"},
    "hijau":      {"base": "#021f12", "primary": "#0f9d58", "accent": "#FBE122", "shadow": "#000000"},
}
FONT_FACES = [("Anton", 400, "anton-latin-400-normal"), ("Inter", 500, "inter-latin-500-normal"),
              ("Inter", 700, "inter-latin-700-normal"), ("Inter", 800, "inter-latin-800-normal"),
              ("Inter", 900, "inter-latin-900-normal"), ("Kaushan Script", 400, "kaushan-script-latin-400-normal"),
              ("Oswald", 500, "oswald-latin-500-normal"), ("Oswald", 700, "oswald-latin-700-normal")]
ICONS = {  # ikon sederhana buatan sendiri (bukan logo resmi)
    "ig": ("#d6249f", '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.4"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4.2"/><circle cx="17.5" cy="6.5" r="1" fill="#fff"/></svg>'),
    "tiktok": ("#111", '<svg width="20" height="22" viewBox="0 0 24 24" fill="#fff"><path d="M14 3h3c.3 2.2 1.7 3.6 4 3.9v3.1c-1.5 0-2.9-.4-4-1.2V16a6 6 0 1 1-6-6v3.2a2.8 2.8 0 1 0 3 2.8z"/></svg>'),
    "yt": ("#e00", '<svg width="20" height="20" viewBox="0 0 24 24" fill="#fff"><path d="M8 5l12 7-12 7z"/></svg>'),
    "x": ("#111", "X"),
    "fb": ("#1877f2", "f"),
}
GHOST = {"mu_news": "UNITED", "fpl_captain": "KAPTEN", "fpl_differential": "DIFF", "price_watch": "HARGA",
         "fixture_preview": "FIXTURE", "engagement_poll": "VOTE", "promo_tool": "FPL"}


def _font_css() -> str:
    css = []
    for fam, w, f in FONT_FACES:
        p = FONTS / f"{f}.woff2"
        if p.exists():
            b = base64.b64encode(p.read_bytes()).decode()
            css.append(f"@font-face{{font-family:'{fam}';font-weight:{w};src:url(data:font/woff2;base64,{b}) format('woff2')}}")
    # LOGO RESMI United Go di setiap konten (menggantikan tulisan "UNITED GO")
    logo = ROOT / "templates" / "assets" / "logo.webp"
    if logo.exists():
        b = base64.b64encode(logo.read_bytes()).decode()
        css.append(".logo{background:url(data:image/webp;base64," + b + ") no-repeat center/contain !important;"
                   "width:132px !important;height:141px !important;padding:0 !important;font-size:0 !important;"
                   "color:transparent !important;transform:none !important;box-shadow:none !important;"
                   "filter:drop-shadow(0 6px 14px rgba(0,0,0,.55))}.logo span{display:none !important}")
    return "\n".join(css)


def pick_theme(kind: str, last: str | None = None, forced: str | None = None) -> str:
    if forced in THEMES:
        return forced
    pref = {"mu_news": ["merah", "biru", "hitam_emas"], "promo_tool": ["hitam_emas", "hijau"],
            "engagement_poll": ["biru", "hitam_emas", "merah"]}.get(kind, ["biru", "hijau", "merah", "hitam_emas"])
    choices = [t for t in pref if t != last] or pref
    return random.choice(choices)


def _headline_html(text: str) -> str:
    """Kata terakhir diberi warna aksen (gaya poster)."""
    words = html.escape(text.strip().upper()).split()
    if len(words) >= 2:
        words[-1] = f'<span class="hl">{words[-1]}</span>'
    return " ".join(words)


class Designer:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        env = Environment(loader=FileSystemLoader(ROOT / "templates"))
        self.tpl = env.get_template("isi.html")
        self.poster = env.get_template("poster.html")
        self.fontcss = _font_css()
        socials = (cfg.get("desain") or {}).get("sosmed") or [{"icon": "ig", "text": cfg["brand"]["handle"]}]
        self.socials = [{"bg": ICONS.get(s["icon"], ("#333", "•"))[0], "glyph": ICONS.get(s["icon"], ("#333", "•"))[1],
                         "text": s["text"]} for s in socials]

    @staticmethod
    def _placement(photo: str | None, focal) -> str:
        """Atur posisi foto supaya WAJAH berada di sepertiga atas poster (tidak tertutup judul / terpotong)."""
        if not photo:
            return ""
        try:
            from PIL import Image
            w, h = Image.open(io.BytesIO(base64.b64decode(photo.split(",", 1)[1]))).size
        except Exception:
            return "background-size:cover;background-position:center 25%"
        return Designer._fit(w, h, focal, 1080, 1350, face_y=400, head_min=150, extra=1.04)

    @staticmethod
    def _fit(w, h, focal, BW, BH, face_y, head_min, extra=1.0) -> str:
        """Hitung ukuran & posisi foto dalam kotak BWxBH: wajah di face_y px, puncak kepala tidak di atas head_min px
        (tidak tertutup logo / terpotong tepi atas). Tanpa zoom berlebihan → wajah tetap utuh."""
        f = tuple(focal or ()) + (None, None, None)
        fx = f[0] if f[0] is not None else 50
        fy = f[1] if f[1] is not None else 30
        top = f[2] if f[2] is not None else max(0, fy - 12)
        s = max(BW / w, BH / h) * extra
        W, H = w * s, h * s
        x = min(0, max(BW - W, BW / 2 - fx / 100 * W))
        y = max(face_y - fy / 100 * H, head_min - top / 100 * H)  # kepala jangan naik melewati head_min
        y = min(0, max(BH - H, y))
        return f"background-size:{W:.0f}px {H:.0f}px;background-position:{x:.0f}px {y:.0f}px"

    @staticmethod
    def _frame_placement(photo: str | None, focal) -> tuple[str, int]:
        """Foto pendukung di bingkai proporsional: tinggi bingkai mengikuti rasio foto (maks 560 px, lebar 952 px);
        bingkai otomatis dipendekkan bila teks slide panjang (lihat skrip di isi.html)."""
        f = tuple(focal or ()) + (None, None)
        pos = f"{f[0] if f[0] is not None else 50}% {f[1] if f[1] is not None else 35}%"
        try:
            from PIL import Image
            w, h = Image.open(io.BytesIO(base64.b64decode(photo.split(",", 1)[1]))).size
        except Exception:
            return f"background-size:cover;background-position:{pos}", 500
        return f"background-size:cover;background-position:{pos}", int(max(400, min(560, 952 * h / w)))

    @staticmethod
    def _slide_placement(photo: str | None, focal) -> str:
        if not photo:
            return ""
        try:
            from PIL import Image
            w, h = Image.open(io.BytesIO(base64.b64decode(photo.split(",", 1)[1]))).size
        except Exception:
            return "background-size:cover;background-position:center 20%"
        return Designer._fit(w, h, focal, 1080, 760, face_y=300, head_min=120)

    def cover_html(self, post: dict, theme: str, photo: str | None = None, cutout: str | None = None,
                   gw: int | None = None, focal=None, points: list | None = None, card: str | None = None) -> str:
        kind = post.get("kind", "")
        layout = "potong" if cutout else "foto" if photo else "tipografi"
        headline = post.get("headline") or post["title"]
        info = post["title"] if post.get("headline") and post["title"].lower() != headline.lower() else ""
        badge = f"GW{gw}" if gw and kind.startswith(("fpl", "price", "fixture", "engagement")) else ""
        return self.poster.render(
            fontcss=self.fontcss, t=THEMES[theme], layout=layout, photo=photo, cutout=cutout,
            ghost=GHOST.get(kind, "UNITED"), badge=badge, label=post.get("kicker", ""),
            script=post.get("subline", ""), headline_html=_headline_html(headline), info=info[:70],
            socials=self.socials, placement=self._placement(photo, focal), points=points or [],
            card=card, fut_css=FUT_CSS)

    def render(self, post: dict, cta: str, out_dir: Path, cover: dict | None = None,
               theme: str = "merah", gw: int | None = None, slide_imgs: list | None = None, single: bool = False) -> list[Path]:
        """slide_imgs: daftar (data_uri, 'photo'|'player', kredit) per slide isi; None = tanpa gambar.
        single=True → hanya 1 gambar (poster + ringkasan poin), dipakai bila foto relevan kurang."""
        cover = cover or {}
        out_dir.mkdir(parents=True, exist_ok=True)
        t = THEMES[theme]
        body = post["slides"][:8]
        if single:
            pts = [re.sub(r"\s+", " ", sl.get("heading", "")).strip()[:46] for sl in body if sl.get("heading")][:3]
            return self._shoot([self.cover_html(post, theme, cover.get("photo"), cover.get("cutout"), gw, cover.get("focal"), pts, cover.get("card"))], out_dir)
        pages = [self.cover_html(post, theme, cover.get("photo"), cover.get("cutout"), gw, cover.get("focal"), card=cover.get("card"))]
        for i, sl in enumerate(body, 1):
            item = slide_imgs[i - 1] if slide_imgs and i - 1 < len(slide_imgs) and slide_imgs[i - 1] else (None, None, "")
            item = list(item) + [None] * 4
            img, kind, credit, focal = item[0], item[1], item[2] or "", item[3]
            if kind == "photo" and img is cover.get("photo") and not focal:
                focal = cover.get("focal")
            pages.append(self.tpl.render(
                s={"type": "body", "kicker": post.get("kicker", ""), "body": sl.get("body", ""), "n": i, "total": len(body)},
                heading_html=_headline_html(sl.get("heading", "")), img=img, img_kind=kind, pos="center 20%", credit=credit,
                placement=(self._slide_placement(img, focal) if kind == "photo" else
                           self._frame_placement(img, focal)[0] if kind == "frame" else ""),
                frame_h=self._frame_placement(img, focal)[1] if kind == "frame" else 0,
                zoom=100, t=t, brand=self.cfg["brand"],
                fontcss=self.fontcss, socials=self.socials))
        pages.append(self.tpl.render(s={"type": "end", "cta": cta}, img=cover.get("photo"), img_kind=None, pos="", zoom=100,
                                     heading_html="", t=t, brand=self.cfg["brand"], fontcss=self.fontcss, socials=self.socials))

        return self._shoot(pages, out_dir)

    @staticmethod
    def _shoot(pages: list, out_dir: Path) -> list[Path]:
        """Render 2x (2160x2700, semi-8K detail) lalu diperkecil halus ke Full HD 1080x1350 → teks & foto lebih tajam."""
        from PIL import Image, ImageFilter
        files = []
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch(channel="chrome")  # Google Chrome bawaan runner GitHub
            except Exception:
                browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1080, "height": 1350}, device_scale_factor=2)
            for i, h in enumerate(pages):
                page.set_content(h, wait_until="load")
                page.evaluate("document.fonts.ready")
                page.wait_for_timeout(250)
                raw = out_dir / f"_raw_{i:02d}.png"
                page.screenshot(path=str(raw), type="png")
                im = Image.open(raw).convert("RGB").resize((1080, 1350), Image.LANCZOS)
                im = im.filter(ImageFilter.UnsharpMask(radius=1.2, percent=60, threshold=2))
                f = out_dir / f"slide_{i:02d}.jpg"  # IG API hanya menerima JPEG
                im.save(f, "JPEG", quality=95, subsampling=0, optimize=True)
                raw.unlink(missing_ok=True)
                files.append(f)
            browser.close()
        return files
