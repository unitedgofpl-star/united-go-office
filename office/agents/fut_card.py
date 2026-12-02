"""Cover konten FPL: foto pemain yang dibahas + kartu bergaya FUT.

Data kartu berasal dari FPL (bukan rating EA): poin musim, gol, assist, harga, form, kepemilikan.
Rating EA (OVR) tidak tersedia di sumber data, jadi kartu menampilkan angka FPL yang nyata.
"""
import html
import re

from office import cover_ai


def _names(p: dict) -> list[str]:
    out = [p.get("second") or "", p.get("name") or "", p.get("full") or ""]
    return [n.strip() for n in out if len(n.strip()) >= 4]


def find_player(post: dict, snap: dict) -> dict | None:
    """Pemain pertama yang disebut di judul, headline, atau isi slide (nama panjang dicek dulu)."""
    players = [p for p in snap.get("players", []) if p.get("code")]
    texts = [post.get("foto") or "", post.get("headline") or "", post.get("title") or ""]
    texts += [f"{s.get('heading', '')} {s.get('body', '')}" for s in post.get("slides", [])[:8]]
    for text in texts:
        low = text.lower()
        if not low.strip():
            continue
        hits = []
        for p in players:
            for name in _names(p):
                if re.search(r"(?<!\w)" + re.escape(name.lower()) + r"(?!\w)", low):
                    hits.append((len(name), p.get("owned", 0), p))
                    break
        if hits:
            # nama paling spesifik (terpanjang), lalu pemain paling populer bila sama
            return max(hits, key=lambda h: (h[0], h[1]))[2]
    return None


def _photo(code) -> str | None:
    """Foto potret resolusi lebih tinggi dulu, lalu foto standar."""
    got = cover_ai._download(f"https://resources.premierleague.com/premierleague/photos/players/250x250/p{code}.png", 3000)
    return got or cover_ai.player_photo(code)


def card_html(p: dict, photo: str) -> str:
    """Kartu FUT (HTML/CSS) dengan data pemain FPL. Ukuran tetap 330×470 px di atas cover."""
    name = html.escape((p.get("second") or p.get("name") or "").upper())
    pos = html.escape(p.get("pos", ""))
    team = html.escape(p.get("team", ""))
    stats = [("GOL", p.get("goals", 0)), ("AST", p.get("assists", 0)),
             ("FORM", f"{float(p.get('form', 0)):.1f}"), ("HARGA", f"£{float(p.get('price', 0)):.1f}")]
    rows = "".join(f'<div class="fs"><b>{v}</b><span>{k}</span></div>' for k, v in stats)
    return (
        '<div class="fut">'
        '<div class="fut-head"><div class="fut-ovr"><b>{pts}</b><span>POIN</span>'
        '<i>{pos} · {team}</i></div><div class="fut-img"><img src="{photo}"></div></div>'
        '<div class="fut-name">{name}</div>'
        '<div class="fut-stats">{rows}</div>'
        '</div>'
    ).format(pts=int(p.get("points", 0)), pos=pos, team=team, photo=photo, name=name, rows=rows,
             own=f"{float(p.get('owned', 0)):.0f}")


FUT_CSS = """
  .fut{position:absolute;right:46px;top:300px;width:330px;height:470px;z-index:3;
       background:linear-gradient(165deg,#f7e08a 0%,#d4a632 45%,#8a6212 100%);
       clip-path:polygon(0 0,100% 0,100% 88%,50% 100%,0 88%);
       filter:drop-shadow(0 18px 26px rgba(0,0,0,.55));color:#1a1206;font-family:Oswald,Inter,Arial,sans-serif}
  .fut-head{position:relative;height:236px}
  .fut-ovr{position:absolute;left:24px;top:22px;z-index:2;text-align:center;line-height:1}
  .fut-ovr b{display:block;font-family:Anton;font-size:96px;font-weight:400}
  .fut-ovr span{display:block;font-weight:700;font-size:30px;letter-spacing:2px}
  .fut-ovr i{display:block;font-style:normal;font-weight:700;font-size:22px;margin-top:6px;letter-spacing:1px}
  .fut-img{position:absolute;right:-4px;top:4px;width:200px;height:232px;overflow:hidden}
  .fut-img img{width:100%;height:100%;object-fit:contain;object-position:bottom}
  .fut-name{position:absolute;left:0;right:0;top:238px;text-align:center;font-family:Anton;font-size:44px;letter-spacing:2px;line-height:1}
  .fut-stats{position:absolute;left:30px;right:30px;top:292px;display:grid;grid-template-columns:1fr 1fr;gap:6px 16px}
  .fs{display:flex;justify-content:space-between;align-items:baseline;border-bottom:2px solid rgba(26,18,6,.35);padding:2px 2px}
  .fs b{font-family:Anton;font-size:28px;font-weight:400}
  .fs span{font-weight:700;font-size:20px;letter-spacing:1px}
"""


def build(post: dict, snap: dict) -> dict | None:
    """Foto pemain (potongan latar) + HTML kartu. None bila pemain atau fotonya tidak ditemukan."""
    p = find_player(post, snap)
    if not p:
        return None
    photo = _photo(p["code"])
    if not photo:
        print(f"[fut] foto {p['name']} tidak tersedia → cover tanpa kartu")
        return None
    print(f"[fut] kartu FUT untuk {p.get('full') or p['name']} ({p['team']}, {p['points']} poin)")
    return {"cutout": photo, "card": card_html(p, photo), "player": p.get("full") or p["name"]}
