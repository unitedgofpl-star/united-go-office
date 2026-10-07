"""WRITER — Agen Copywriter.
Mengubah data Scout jadi naskah carousel (slide) + caption bahasa Indonesia.
"""
from office import llm

SYSTEM = (
    "Kamu admin konten akun Instagram '{handle}' ({tagline}). Gaya: santai, gaul tapi sopan, "
    "khas fans MU Indonesia, banyak energi, emoji secukupnya. Jangan pernah menyalin kalimat berita; "
    "tulis ulang dengan kata-kata sendiri dan jangan mengarang fakta di luar data yang diberikan."
)


def _fmt(p: dict) -> str:
    return f"{p['name']} ({p['team']}, {p['pos']}, £{p['price']}m) form {p['form']} | owned {p['owned']}%"


class Writer:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.system = SYSTEM.format(handle=cfg["brand"]["handle"], tagline=cfg["brand"]["tagline"])

    def _llm_post(self, brief: str, fallback: dict) -> dict:
        prompt = (
            f"{brief}\n\nBuat konten carousel Instagram. Format JSON:\n"
            '{"title": "judul cover max 6 kata", "kicker": "label kecil di atas judul max 3 kata",'
            ' "slides": [{"heading": "max 5 kata", "body": "max 25 kata"}],'
            ' "caption": "caption 60-120 kata dengan hook kuat di kalimat pertama dan pertanyaan di akhir",'
            ' "hashtags": ["#..."]}\nSlides 3 sampai 5 buah.'
        )
        out = llm.ask_json(prompt, self.system, fallback)
        out.setdefault("slides", fallback["slides"])
        out.setdefault("hashtags", [])
        return out

    # ---------- jenis konten ----------
    def write(self, kind: str, snap: dict, picks: dict, news: list[dict]) -> dict:
        gw = snap["gw"]
        if kind == "fpl_captain":
            top = picks["captain"][:3]
            fb = {"kicker": f"FPL GW{gw}", "title": "Pilihan Kapten Minggu Ini",
                  "slides": [{"heading": f"#{i+1} {p['name']}", "body": f"{p['team']} · form {p['form']} · xGI {p['xgi']} · dimiliki {p['owned']}%"} for i, p in enumerate(top)],
                  "caption": f"Bingung pilih kapten GW{gw}? 🤔 Ini 3 kandidat terkuat versi data United Go. Kamu pilih siapa? Tulis di komentar! 👇"}
            brief = f"Topik: rekomendasi kapten FPL GW{gw}. Data:\n" + "\n".join(map(_fmt, top))
        elif kind == "fpl_differential":
            top = picks["differential"][:4]
            fb = {"kicker": f"FPL GW{gw}", "title": "Differential Rahasia",
                  "slides": [{"heading": p["name"], "body": f"Cuma dimiliki {p['owned']}% manajer, form {p['form']}. Harga £{p['price']}m."} for p in top],
                  "caption": f"Mau naik rank? Butuh pemain yang JARANG dipakai orang. 🕵️ Ini differential GW{gw}. Siapa yang udah punya?"}
            brief = f"Topik: pemain differential FPL (kepemilikan <10%) GW{gw}. Data:\n" + "\n".join(map(_fmt, top))
        elif kind == "price_watch":
            up, down = picks["risers"][:3], picks["fallers"][:3]
            fb = {"kicker": "PRICE WATCH", "title": "Siapa Naik, Siapa Turun?",
                  "slides": [{"heading": "📈 Berpotensi naik", "body": ", ".join(p["name"] for p in up)},
                             {"heading": "📉 Berpotensi turun", "body": ", ".join(p["name"] for p in down)},
                             {"heading": "Tips", "body": "Transfer lebih awal kalau target kamu sedang diburu banyak manajer."}],
                  "caption": "Harga pemain FPL bergerak tiap malam! 💸 Cek siapa yang lagi diburu & siapa yang ditinggal. Kamu mau transfer siapa?"}
            brief = "Topik: prediksi harga pemain FPL. Banyak dibeli:\n" + "\n".join(map(_fmt, up)) + "\nBanyak dijual:\n" + "\n".join(map(_fmt, down))
        elif kind == "fixture_preview":
            fx = snap["fixtures"][:5]
            fb = {"kicker": f"GW{gw} PREVIEW", "title": "Jadwal & Tingkat Kesulitan",
                  "slides": [{"heading": f"{f['home']} vs {f['away']}", "body": f"Kesulitan: {f['home']} {f['h_diff']}/5 · {f['away']} {f['a_diff']}/5"} for f in fx],
                  "caption": f"Preview GW{gw}! 🗓️ Fixture mana yang paling empuk buat aset FPL kamu? Diskusi di kolom komentar 👇"}
            brief = f"Topik: preview jadwal GW{gw} dengan rating kesulitan (1 mudah - 5 sulit):\n" + "\n".join(f"{f['home']} vs {f['away']} ({f['h_diff']}/{f['a_diff']})" for f in fx)
        elif kind == "mu_news":
            n = news[:3] if news else []
            mu = picks["mu"][:3]
            heads = [x["title"] for x in n] or ["Update skuad Manchester United minggu ini"]
            fb = {"kicker": "MU UPDATE", "title": "Kabar Terbaru Old Trafford",
                  "slides": [{"heading": "Rangkuman", "body": h[:120]} for h in heads[:3]] +
                            [{"heading": "Aset FPL MU", "body": ", ".join(f"{p['name']} (form {p['form']})" for p in mu)}],
                  "caption": "Update terbaru dari Old Trafford! 🔴 Gimana menurut kalian, Reds? Glory Glory Man United!"}
            brief = ("Topik: rangkuman kabar Manchester United. Judul berita (tulis ulang, jangan disalin):\n- "
                     + "\n- ".join(heads) + "\nAset FPL MU dalam form: " + ", ".join(map(_fmt, mu)))
        elif kind == "engagement_poll":
            a, b = picks["captain"][0], picks["captain"][1]
            fb = {"kicker": "VOTING", "title": f"{a['name']} atau {b['name']}?",
                  "slides": [{"heading": a["name"], "body": f"Form {a['form']} · £{a['price']}m"},
                             {"heading": b["name"], "body": f"Form {b['form']} · £{b['price']}m"},
                             {"heading": "Kamu pilih siapa?", "body": "Jawab di komentar: A atau B!"}],
                  "caption": f"DEBAT GW{gw}! ⚔️ {a['name']} vs {b['name']} — siapa lebih layak dibawa? Komen A atau B!"}
            brief = f"Topik: polling debat FPL antara {_fmt(a)} vs {_fmt(b)}. Pancing komentar sebanyak mungkin."
        elif kind == "promo_tool":
            fb = {"kicker": "TOOLS GRATIS", "title": "Skuad FPL-mu Dinilai AI",
                  "slides": [{"heading": "Rating skuad", "body": "Masukkan ID FPL, dapat nilai skuad instan."},
                             {"heading": "Rekomendasi transfer", "body": "Siapa yang harus dijual & dibeli minggu ini."},
                             {"heading": "Strategi chip", "body": "Kapan Wildcard, Bench Boost, Triple Captain."},
                             {"heading": "Cara akses", "body": "Klik link di bio @unitedgo.id"}],
                  "caption": "Capek mikir transfer sendirian? 😮‍💨 Pakai FPL Squad Hack — rating skuad, saran transfer & strategi chip dalam satu klik. Link di bio! 🔗"}
            brief = "Topik: promosi tool gratis 'FPL Squad Hack' (rating skuad, rekomendasi transfer, strategi chip, bilingual). Soft-selling, fokus manfaat."
        else:
            raise ValueError(f"Jenis konten tidak dikenal: {kind}")

        fb["hashtags"] = []
        post = self._llm_post(brief, fb)
        post["kind"] = kind
        post["gw"] = gw
        return post
