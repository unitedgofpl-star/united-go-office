"""DESIGNER — Agen Desain Grafis.
Merender naskah jadi carousel JPEG 1080x1350 (rasio 4:5, ideal untuk feed IG)
memakai template HTML + browser headless. 100% gratis, tanpa Canva.
Catatan hak cipta: template hanya berisi teks & warna brand — sengaja tanpa
logo klub atau foto pemain resmi.
"""
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]


class Designer:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.tpl = Environment(loader=FileSystemLoader(ROOT / "templates")).get_template("slide.html")

    def render(self, post: dict, cta: str, out_dir: Path, cover_bg: str | None = None) -> list[Path]:
        out_dir.mkdir(parents=True, exist_ok=True)
        slides = [{"type": "cover", "kicker": post.get("kicker", ""), "title": post["title"], "bg": cover_bg}]
        for i, s in enumerate(post["slides"][:8], 1):
            slides.append({"type": "body", "kicker": post.get("kicker", ""), "heading": s.get("heading", ""),
                           "body": s.get("body", ""), "n": i})
        slides.append({"type": "end", "cta": cta})

        files = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1080, "height": 1350})
            for i, s in enumerate(slides):
                html = self.tpl.render(s=s, c=self.cfg["brand"]["colors"], brand=self.cfg["brand"])
                page.set_content(html, wait_until="networkidle")
                page.wait_for_timeout(300)  # beri waktu font termuat
                f = out_dir / f"slide_{i:02d}.jpg"  # IG API hanya menerima JPEG
                page.screenshot(path=str(f), type="jpeg", quality=92)
                files.append(f)
            browser.close()
        return files
