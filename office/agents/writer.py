"""WRITER — Agen Copywriter.
Mengubah data Scout jadi naskah carousel (slide) + caption bahasa Indonesia.

Dua mode:
1. AI (Gemini/Groq) kalau tersedia.
2. Copywriter bawaan (tanpa AI) — tetap informatif & bervariasi: memakai data
   form, xGI, kepemilikan, lawan & tingkat kesulitan laga, dengan bank kalimat
   yang dipilih acak supaya postingan tidak terasa template.
"""
import random
import re

from office import llm

SYSTEM = (
    "Kamu admin konten akun Instagram '{handle}' ({tagline}). Gaya: santai, gaul tapi sopan, "
    "khas fans MU Indonesia, banyak energi, emoji secukupnya. Jangan pernah menyalin kalimat berita; "
    "tulis ulang dengan kata-kata sendiri dan jangan mengarang fakta di luar data yang diberikan."
)

R = random.Random()

# ---------- bank kalimat (copywriter bawaan) ----------
HOOKS = {
    "fpl_captain": [
        "Deadline GW{gw} makin dekat, ban kapten mau dipasang ke siapa? 🧢",
        "Salah pilih kapten = poin melayang. Ini kandidat terkuat GW{gw} versi data 📊",
        "Kapten GW{gw}: main aman atau ambil risiko? Cek dulu datanya 👇",
    ],
    "fpl_differential": [
        "Mau salip rival di mini-league? Kuncinya pemain yang JARANG dipakai orang 🕵️",
        "Rank stagnan? Saatnya cari differential. Ini pilihan GW{gw} 💎",
        "Pemain murah, jarang dimiliki, tapi lagi on fire. Differential GW{gw} 🔥",
    ],
    "price_watch": [
        "Harga pemain FPL bergerak tiap malam 💸 Jangan sampai telat transfer!",
        "Siapa yang lagi diburu manajer & siapa yang ditinggal? Price watch GW{gw} 📈📉",
        "Transfer sekarang atau nanti? Cek dulu pergerakan harga ini 👀",
    ],
    "fixture_preview": [
        "Jadwal GW{gw} sudah keluar! Laga mana yang paling empuk? 🗓️",
        "Planning transfer dimulai dari baca fixture. Ini peta GW{gw} 🗺️",
        "Fixture GW{gw}: siapa dapat lawan ringan, siapa ketemu tim berat? 👇",
    ],
    "mu_news": [
        "Update dari Old Trafford, Reds! 🔴",
        "Kabar terbaru Setan Merah minggu ini 👹",
        "Rangkuman cepat seputar Manchester United 🔴⚪",
    ],
    "engagement_poll": [
        "DEBAT GW{gw}! ⚔️ Cuma boleh pilih satu:",
        "Pilihan sulit minggu ini 😤 Kamu tim siapa?",
        "Voting dibuka! 🗳️ Siapa lebih layak di skuad kamu GW{gw}?",
    ],
    "promo_tool": [
        "Capek mikir transfer sendirian? 😮‍💨",
        "Skuad FPL-mu sebenarnya sebagus apa? Cek nilainya sekarang 📊",
        "Biar keputusan transfer nggak cuma feeling 🎯",
    ],
}
CLOSERS = [
    "Kamu pilih siapa? Tulis di komentar 👇",
    "Setuju atau ada pilihan lain? Komen di bawah! 💬",
    "Tag teman satu mini-league kamu biar nggak ketinggalan 👀",
    "Simpan postingan ini buat referensi sebelum deadline 📌",
]
DIFF_WORD = {1: "sangat mudah", 2: "mudah", 3: "sedang", 4: "sulit", 5: "sangat sulit"}


def _fmt(p: dict) -> str:
    return f"{p['name']} ({p['team']}, {p['pos']}, £{p['price']}m) form {p['form']} | owned {p['owned']}%"


def _fixture_map(snap: dict) -> dict:
    """team -> (lawan, H/A, kesulitan) untuk GW berikutnya."""
    m = {}
    for f in snap.get("fixtures", []):
        m.setdefault(f["home"], (f["away"], "H", f["h_diff"]))
        m.setdefault(f["away"], (f["home"], "A", f["a_diff"]))
    return m


# ---------- pemeriksaan bahasa: naskah WAJIB bahasa Indonesia ----------
_ID_WORDS = set("yang dan di ke dari untuk ini itu dengan akan sudah tidak pada ada bisa oleh juga saat karena tapi "
                "namun atau bahwa mereka kami kita dia para lebih sangat masih lagi kembali baru gaya jadi".split())
_EN_WORDS = set("the and of to is was were are with for on has have had after will would could from as at by its their "
                "his her who says said told reveals this that what how why not be been about over into new".split())


def indonesian(*texts: str) -> bool:
    """Heuristik: teks dianggap bahasa Indonesia kecuali kata Inggris jelas lebih banyak."""
    words = re.findall(r"[a-zA-Z]+", " ".join(t for t in texts if t).lower())
    en = sum(w in _EN_WORDS for w in words)
    idn = sum(w in _ID_WORDS for w in words)
    return not (en >= 2 and en > idn)


def _naskah_texts(out: dict) -> list[str]:
    return [out.get("title", ""), out.get("headline", ""), out.get("subline", ""), out.get("caption", "")] + [
        f"{sl.get('heading', '')} {sl.get('body', '')}" for sl in out.get("slides", []) if isinstance(sl, dict)]


class Writer:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.system = SYSTEM.format(handle=cfg["brand"]["handle"], tagline=cfg["brand"]["tagline"])

    def _llm_post(self, brief: str, fallback: dict) -> dict:
        prompt = (
            f"{brief}\n\nBuat konten carousel Instagram. Format JSON:\n"
            '{"headline": "2-3 kata gaya poster media olahraga, huruf kapital, WAJIB SPESIFIK berisi nama tokoh/inti berita '
            '(contoh: BRUNO BERTAHAN, POCHETTINO MASUK?, MERAH MARTINEZ, DERBY PANAS, KAPTEN GW6). DILARANG judul umum seperti '
            'KABAR MU, INFO MU, UPDATE MU, BERITA MU, KABAR UNITED",'
            ' "subline": "frasa pemanis 2-4 kata gaya tulisan tangan yang NYAMBUNG dengan isi berita (contoh: Bikin nyesek abis, '
            'Here we go!, Akhirnya resmi, Wajib pasang). DILARANG: Update terbaru Red Devils, Kabar terbaru",'
            ' "title": "judul cover max 6 kata", "kicker": "label kecil di atas judul max 3 kata",'
            ' "foto": "nama lengkap (ejaan Inggris) ORANG UTAMA berita untuk foto cover, contoh: Bruno Fernandes",'
            ' "slides": [{"heading": "max 5 kata", "body": "18-35 kata yang MENJELASKAN poin ini (fakta + konteks dari artikel)",'
            ' "foto": "nama lengkap (ejaan Inggris) SATU orang yang dibahas di slide ini, persis seperti di artikel, contoh: Lisandro Martinez, Ruben Amorim. Boleh nama stadion (Old Trafford) bila slide membahas stadion. Kosongkan \"\" bila slide tidak membahas orang/tempat tertentu", "gambar": "2-4 kata BAHASA INGGRIS untuk foto pendukung bila tidak ada foto orang, mis. Old Trafford stadium, football injury treatment, empty stadium seats"}],'
            ' "caption": "caption 60-120 kata dengan hook kuat di kalimat pertama dan pertanyaan di akhir",'
            ' "hashtags": ["#..."]}\nSlides 3 sampai 5 buah.'
        )
        out = llm.ask_json(prompt, self.system, fallback)
        if out is fallback or not indonesian(*_naskah_texts(out)):
            print("[writer] naskah bukan bahasa Indonesia → minta ulang dalam bahasa Indonesia")
            retry = llm.ask_json(prompt + "\nPENTING: SELURUH teks (judul, subline, headline, slide, caption) WAJIB dalam "
                                 "BAHASA INDONESIA. Nama orang dan klub boleh ejaan Inggris, tapi kalimatnya harus Indonesia. "
                                 "Jangan menyalin judul berbahasa Inggris dari bahan.", self.system, fallback)
            if retry is not fallback and indonesian(*_naskah_texts(retry)):
                out = retry
            else:
                print("[writer] naskah tetap tidak berbahasa Indonesia → ditandai gagal bahasa")
                return {**fallback, "_gagal_bahasa": True}
        for k in ("title", "kicker", "caption", "slides"):
            if not out.get(k):
                out[k] = fallback[k]
        # judul umum/berulang → pakai judul berita yang spesifik
        generic = re.compile(r"^(KABAR|INFO|UPDATE|BERITA)\s+(MU|UNITED|MAN UTD|RED DEVILS)\W*$", re.I)
        if not out.get("headline") or generic.match(out["headline"].strip()):
            out["headline"] = " ".join(out["title"].upper().split()[:3])
        if re.search(r"update terbaru|kabar terbaru|info terbaru", out.get("subline", ""), re.I):
            out["subline"] = R.choice(["Gimana nih, Reds?", "Setuju gak?", "Serius nih?", "Wajib tahu!", "Panas nih!", "Ini dia!"])
        out.setdefault("hashtags", [])
        return out

    @staticmethod
    def _caption(kind: str, gw: int, middle: list[str]) -> str:
        hook = R.choice(HOOKS[kind]).format(gw=gw)
        return "\n\n".join([hook, "\n".join(middle), R.choice(CLOSERS)]).strip()

    # ---------- jenis konten ----------
    def write(self, kind: str, snap: dict, picks: dict, news: list[dict], topic: str | None = None) -> dict:
        post_sources = []
        gw = snap["gw"]
        fx = _fixture_map(snap)

        def vs(p):  # "vs ARS (H) · laga mudah"
            if p["team"] not in fx:
                return "jadwal belum tersedia"
            opp, ha, d = fx[p["team"]]
            return f"vs {opp} ({ha}) · laga {DIFF_WORD.get(d, 'sedang')}"

        if kind == "fpl_captain":
            pool = picks["captain"][:6]
            top = sorted(pool, key=lambda p: p["form"] * 2 + p["xgi"] - fx.get(p["team"], ("", "", 3))[2] * 0.8,
                         reverse=True)[:3]
            labels = ["Pilihan utama", "Alternatif kuat", "Opsi berani"]
            fb = {"kicker": f"FPL GW{gw}", "title": R.choice(["Siapa Kapten Kamu?", "Kandidat Kapten Terkuat", "Ban Kapten GW Ini"]),
                  "slides": [{"heading": f"{labels[i]}: {p['name']}",
                              "body": f"{vs(p)}. Form {p['form']}, xGI {p['xgi']}, dimiliki {p['owned']}% manajer."}
                             for i, p in enumerate(top)],
                  "caption": self._caption(kind, gw, [f"{i+1}. {p['name']} — {vs(p)}" for i, p in enumerate(top)])}
            brief = f"Topik: rekomendasi kapten FPL GW{gw}. Data:\n" + "\n".join(f"{_fmt(p)} | {vs(p)}" for p in top)

        elif kind == "fpl_differential":
            top = picks["differential"][:4]
            fb = {"kicker": f"FPL GW{gw}", "title": R.choice(["Differential Rahasia", "Senjata Naik Rank", "Pemain Anti-Mainstream"]),
                  "slides": [{"heading": f"{p['name']} · £{p['price']}m",
                              "body": f"Cuma dimiliki {p['owned']}% manajer tapi form {p['form']}. {vs(p).capitalize()}."}
                             for p in top],
                  "caption": self._caption(kind, gw, [f"💎 {p['name']} ({p['team']}) — {p['owned']}% owned, form {p['form']}" for p in top])}
            brief = f"Topik: pemain differential FPL (kepemilikan <10%) GW{gw}. Data:\n" + "\n".join(f"{_fmt(p)} | {vs(p)}" for p in top)

        elif kind == "price_watch":
            up, down = picks["risers"][:3], picks["fallers"][:3]
            net = lambda p: p["transfers_in"] - p["transfers_out"]
            fb = {"kicker": "PRICE WATCH", "title": "Siapa Naik, Siapa Turun?",
                  "slides": [{"heading": f"📈 {p['name']}", "body": f"Dibeli {net(p):,} manajer lebih banyak dari yang menjual. Harga £{p['price']}m berpotensi naik.".replace(",", ".")} for p in up[:2]]
                            + [{"heading": f"📉 {p['name']}", "body": f"Dijual {abs(net(p)):,} manajer lebih banyak dari yang membeli. Waspada harga turun.".replace(",", ".")} for p in down[:2]]
                            + [{"heading": "Tips", "body": "Target lagi diburu? Transfer lebih awal sebelum harganya naik."}],
                  "caption": self._caption(kind, gw, ["📈 Diburu: " + ", ".join(p["name"] for p in up),
                                                      "📉 Ditinggal: " + ", ".join(p["name"] for p in down)])}
            brief = "Topik: prediksi harga pemain FPL. Banyak dibeli:\n" + "\n".join(map(_fmt, up)) + "\nBanyak dijual:\n" + "\n".join(map(_fmt, down))

        elif kind == "fixture_preview":
            fxs = snap["fixtures"][:8]
            sides = [(f["home"], f["h_diff"], f["away"]) for f in fxs] + [(f["away"], f["a_diff"], f["home"]) for f in fxs]
            easy = sorted([x for x in sides if x[1] <= 2], key=lambda x: x[1])[:4] or sorted(sides, key=lambda x: x[1])[:3]
            hard = sorted([x for x in sides if x[1] >= 4 and x not in easy], key=lambda x: -x[1])[:3]
            mu = next((f for f in fxs if "MUN" in (f["home"], f["away"])), None)
            slides = [{"heading": "🟢 Laga Paling Empuk", "body": " · ".join(f"{t} vs {o}" for t, d, o in easy)},
                      {"heading": "🔴 Laga Paling Berat", "body": " · ".join(f"{t} vs {o}" for t, d, o in hard) or "Tidak ada laga super berat minggu ini."}]
            if mu:
                d = mu["h_diff"] if mu["home"] == "MUN" else mu["a_diff"]
                slides.append({"heading": f"🔴 MU: {mu['home']} vs {mu['away']}",
                               "body": f"Tingkat kesulitan untuk MU: {d}/5 ({DIFF_WORD.get(d, 'sedang')}). Aset MU layak dipertahankan?"})
            slides.append({"heading": "Strategi", "body": "Prioritaskan aset dari tim berjadwal empuk untuk kapten & transfer minggu ini."})
            fb = {"kicker": f"GW{gw} PREVIEW", "title": "Peta Fixture Minggu Ini", "slides": slides,
                  "caption": self._caption(kind, gw, ["🟢 Empuk: " + ", ".join(t for t, _, _ in easy),
                                                      "🔴 Berat: " + ", ".join(t for t, _, _ in hard)])}
            brief = f"Topik: preview jadwal GW{gw} dengan rating kesulitan (1 mudah - 5 sulit):\n" + "\n".join(
                f"{f['home']} vs {f['away']} ({f['h_diff']}/{f['a_diff']})" for f in fxs)

        elif kind == "mu_news":
            mu = picks["mu"][:3]
            main = news[0] if news else None
            heads = [x["title"] for x in news[:4]]
            slides = [{"heading": f"Kabar #{i+1}", "body": h[:150]} for i, h in enumerate(heads[:3])]
            if not slides:
                slides = [{"heading": "Update Skuad", "body": "Pantau terus kabar Setan Merah bersama United Go."}]
            fb = {"kicker": "MU UPDATE", "title": (main["title"][:48] if main else R.choice(["Kabar Terbaru Old Trafford", "Update Setan Merah"])),
                  "slides": slides,
                  "caption": self._caption(kind, gw, ["Gimana pendapat kalian, Reds? 🔴"])}
            brief = ("Topik: berita Manchester United" + (f" tentang '{topic}'" if topic else "") + ".\n"
                     "TULIS ULANG dengan kata-katamu sendiri dalam bahasa Indonesia gaul-sopan; jangan menerjemahkan kalimat per kalimat, "
                     "jangan menyalin, jangan menambah fakta/angka/kutipan yang tidak ada di bahan. Kalau ini rumor, sebut sebagai rumor.\n"
                     + (f"Berita utama: {main['title']}\nIsi ringkas (bahan, bahasa asli): {main.get('body','')[:2000]}\n" if main else "")
                     + "Judul berita lain: " + " | ".join(heads[1:4]))
            post_sources = sorted({x["source"] for x in news[:4]})

        elif kind == "engagement_poll":
            a, b = R.sample(picks["captain"][:4], 2)
            fb = {"kicker": "VOTING", "title": f"{a['name']} atau {b['name']}?",
                  "slides": [{"heading": f"🅰️ {a['name']}", "body": f"Form {a['form']} · xGI {a['xgi']} · £{a['price']}m · {vs(a)}"},
                             {"heading": f"🅱️ {b['name']}", "body": f"Form {b['form']} · xGI {b['xgi']} · £{b['price']}m · {vs(b)}"},
                             {"heading": "Kamu pilih siapa?", "body": "Jawab di komentar: A atau B! Alasan terbaik kami pin 📌"}],
                  "caption": self._caption(kind, gw, [f"🅰️ {a['name']} ({vs(a)})", f"🅱️ {b['name']} ({vs(b)})", "Komen A atau B!"])}
            brief = f"Topik: polling debat FPL antara {_fmt(a)} ({vs(a)}) vs {_fmt(b)} ({vs(b)}). Pancing komentar."

        elif kind == "promo_tool":
            fb = {"kicker": "TOOLS GRATIS", "title": "Skuad FPL-mu Dinilai AI",
                  "slides": [{"heading": "Rating skuad", "body": "Masukkan ID FPL, dapat nilai skuad instan."},
                             {"heading": "Rekomendasi transfer", "body": "Siapa yang harus dijual & dibeli minggu ini."},
                             {"heading": "Strategi chip", "body": "Kapan Wildcard, Bench Boost, Triple Captain."},
                             {"heading": "Cara akses", "body": "Klik link di bio @unitedgo.id — gratis!"}],
                  "caption": self._caption(kind, gw, ["FPL Squad Hack: rating skuad, saran transfer & strategi chip dalam satu klik.",
                                                      "Gratis, bahasa Indonesia, link di bio 🔗"])}
            brief = "Topik: promosi tool gratis 'FPL Squad Hack' (rating skuad, rekomendasi transfer, strategi chip, bilingual). Soft-selling."
        else:
            raise ValueError(f"Jenis konten tidak dikenal: {kind}")

        fb["hashtags"] = ["#FPL", "#FantasyPremierLeague", f"#GW{gw}"] if kind != "mu_news" else ["#MUFCNews", "#OldTrafford"]
        if topic and kind != "mu_news":
            brief += f"\nArahan khusus dari admin: {topic}"
        post = self._llm_post(brief, fb)
        if kind == "mu_news" and post.get("_gagal_bahasa"):
            # berita MU yang tidak bisa ditulis dalam bahasa Indonesia tidak boleh tayang → ganti konten polling
            print("[writer] berita MU gagal bahasa Indonesia → diganti 'engagement_poll'")
            return self.write("engagement_poll", snap, picks, [], None)
        if kind == "mu_news" and llm.LAST == "cadangan":
            # berita asing tanpa AI tidak layak tayang (bahasa & hak cipta) → ganti konten polling
            print("[writer] AI tidak tersedia untuk berita MU → diganti 'engagement_poll'")
            return self.write("engagement_poll", snap, picks, [], None)
        if post_sources:
            post["caption"] = post["caption"].rstrip() + "\n\n📰 Sumber: " + ", ".join(post_sources)
        post["kind"] = kind
        post["gw"] = gw
        return post
