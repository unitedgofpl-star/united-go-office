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
import io
import html
import random
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from playwright.sync_api import sync_playwright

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
        fx, fy = (focal or (50, 30))
        s = max(1080 / w, 1350 / h) * 1.04  # sedikit lebih besar agar bisa digeser
        W, H = w * s, h * s
        x = min(0, max(1080 - W, 540 - fx / 100 * W))
        y = min(0, max(1350 - H, 400 - fy / 100 * H))  # wajah ke ±30% tinggi poster
        return f"background-size:{W:.0f}px {H:.0f}px;background-position:{x:.0f}px {y:.0f}px"

    def cover_html(self, post: dict, theme: str, photo: str | None = None, cutout: str | None = None,
                   gw: int | None = None, focal=None) -> str:
        kind = post.get("kind", "")
        layout = "potong" if cutout else "foto" if photo else "tipografi"
        headline = post.get("headline") or post["title"]
        info = post["title"] if post.get("headline") and post["title"].lower() != headline.lower() else ""
        badge = f"GW{gw}" if gw and kind.startswith(("fpl", "price", "fixture", "engagement")) else ""
        return self.poster.render(
            fontcss=self.fontcss, t=THEMES[theme], layout=layout, photo=photo, cutout=cutout,
            ghost=GHOST.get(kind, "UNITED"), badge=badge, label=post.get("kicker", ""),
            script=post.get("subline", ""), headline_html=_headline_html(headline), info=info[:70],
            socials=self.socials, placement=self._placement(photo, focal))

    def render(self, post: dict, cta: str, out_dir: Path, cover: dict | None = None,
               theme: str = "merah", gw: int | None = None, slide_imgs: list | None = None) -> list[Path]:
        """slide_imgs: daftar (data_uri, 'photo'|'player', kredit) per slide isi; None = tanpa gambar."""
        cover = cover or {}
        out_dir.mkdir(parents=True, exist_ok=True)
        t = THEMES[theme]
        body = post["slides"][:8]
        crops = [("50% 30%", 115), ("25% 25%", 140), ("75% 35%", 140), ("50% 60%", 130), ("35% 15%", 155)]
        pages = [self.cover_html(post, theme, cover.get("photo"), cover.get("cutout"), gw, cover.get("focal"))]
        for i, sl in enumerate(body, 1):
            item = slide_imgs[i - 1] if slide_imgs and i - 1 < len(slide_imgs) and slide_imgs[i - 1] else (None, None, "")
            img, kind, credit = (tuple(item) + ("",))[:3]
            pos, zoom = crops[i % len(crops)]
            if kind == "photo" and zoom < 100:
                zoom = 100
            pages.append(self.tpl.render(
                s={"type": "body", "kicker": post.get("kicker", ""), "body": sl.get("body", ""), "n": i, "total": len(body)},
                heading_html=_headline_html(sl.get("heading", "")), img=img, img_kind=kind, pos=pos, credit=credit,
                zoom=max(zoom, 100) if kind == "photo" else 100, t=t, brand=self.cfg["brand"],
                fontcss=self.fontcss, socials=self.socials))
        pages.append(self.tpl.render(s={"type": "end", "cta": cta}, img=cover.get("photo"), img_kind=None, pos="", zoom=100,
                                     heading_html="", t=t, brand=self.cfg["brand"], fontcss=self.fontcss, socials=self.socials))

        files = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1080, "height": 1350})
            for i, h in enumerate(pages):
                page.set_content(h, wait_until="load")
                page.evaluate("document.fonts.ready")
                page.wait_for_timeout(200)
                f = out_dir / f"slide_{i:02d}.jpg"  # IG API hanya menerima JPEG
                page.screenshot(path=str(f), type="jpeg", quality=92)
                files.append(f)
            browser.close()
        return files
