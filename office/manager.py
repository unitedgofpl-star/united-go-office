"""MANAGER — Kepala Kantor.
Membaca kalender, membagi tugas ke tiap agen, dan mencatat hasilnya.
Setiap shift juga dicatat ke output/status.json supaya Markas 3D bisa
menampilkan pekerjaan yang benar-benar terjadi.
"""
import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from office import cover_ai, llm, notify, photos, share
from office.agents.analyst import Analyst
from office.agents.community import Community
from office.agents.designer import Designer, pick_theme
from office.agents.monetizer import Monetizer, load_state, save_state
from office.agents import fut_card
from office.agents.publisher import Publisher
from office.agents.scout import Scout
from office.agents.writer import Writer

ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo("Asia/Jakarta")  # audiens mayoritas WIB
LABELS = {"fpl_captain": "Kapten FPL", "fpl_differential": "Differential FPL", "price_watch": "Price Watch",
          "fixture_preview": "Preview Fixture", "mu_news": "Kabar MU", "engagement_poll": "Polling Debat",
          "promo_tool": "Promo FPL Squad Hack"}


def _clean(text: str) -> str:
    """Hapus token/kunci dari pesan error sebelum dipublikasikan."""
    text = re.sub(r"(access_token|key|token)=[^&\s'\"]+", r"\1=***", str(text))
    return re.sub(r"EAA[A-Za-z0-9]{20,}", "***", text)[:240]


class Manager:
    def __init__(self):
        self.cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
        self.state = load_state()

    def pick_kind(self, slot: int, kind: str | None = None) -> str:
        if kind:
            return kind
        today = self.cfg["calendar"][datetime.now(TZ).weekday()]
        chosen = today[slot % len(today)]
        w = self.state.get("weights", {})
        if w and w.get(chosen, 1) < 0.5:  # konten lemah → ganti yang terbaik
            best = max(w, key=w.get)
            print(f"[manager] '{chosen}' performanya rendah ({w[chosen]}x), diganti '{best}'")
            chosen = best
        return chosen

    # ---------- status untuk Markas 3D ----------
    def _step(self, run: dict, agent: str, msg: str, ok: bool = True):
        run["steps"].append({"agent": agent, "msg": msg, "ok": ok, "t": datetime.now(TZ).isoformat(timespec="seconds")})

    def _save_run(self, run: dict):
        run["finished"] = datetime.now(TZ).isoformat(timespec="seconds")
        runs = self.state.setdefault("runs", [])
        runs.append(run)
        self.state["runs"] = runs[-20:]
        status = {"updated": run["finished"], "brand": self.cfg["brand"]["handle"], "runs": self.state["runs"]}
        (ROOT / "output").mkdir(exist_ok=True)
        (ROOT / "output" / "status.json").write_text(json.dumps(status, ensure_ascii=False, indent=1))

    def _topic_image(self, sl: dict, text: str, picker) -> tuple | None:
        """Foto pendukung non-orang (stadion, suasana, cedera, dll.) dari artikel atau sumber bebas lisensi,
        dicek AI cocok dengan isi slide. Ditampilkan dalam bingkai proporsional ('frame')."""
        q = (sl.get("gambar") or "").strip()
        if not q:
            return None
        try:
            got = picker.pick(q, text, need_person=False)
            if got and got[1] == "photo":
                return got[0], "frame", got[2], got[3]
        except Exception as e:
            print(f"[foto] foto pendukung artikel gagal: {e}")
        try:
            import base64
            import tempfile
            from office.media_bebas import FreeMedia
            if not hasattr(self, "_fm"):
                self._fm = FreeMedia(self.cfg, Path(tempfile.mkdtemp()))
            got = self._fm.topic_photo(q, text)
            if got:
                mime = "image/png" if got[0][:4] == b"\x89PNG" else "image/jpeg"
                return f"data:{mime};base64," + base64.b64encode(got[0]).decode(), "frame", got[1], None
        except Exception as e:
            print(f"[foto] foto pendukung bebas lisensi gagal: {e}")
        return None

    def _slide_images(self, kind: str, post: dict, snap: dict, cover: dict, picker=None) -> list | None:
        """Gambar tiap slide isi → daftar (data_uri, 'photo'|'player', kredit).
        Berita MU: foto berbeda & relevan per slide (PhotoPicker). FPL: foto pemain yang dibahas."""
        slides = post["slides"][:8]
        fallback = (cover["photo"], "photo", cover.get("credit", ""), cover.get("focal")) if cover.get("photo") else None
        if picker:
            out = []
            for sl in slides:
                text = f"{sl.get('heading', '')}. {sl.get('body', '')}"
                subject = (sl.get("foto") or "").strip() or photos.guess_subject(text)
                got = picker.pick(subject, text, need_person=True) if subject else None  # 1) foto orang yang BENAR
                if not got:
                    got = self._topic_image(sl, text, picker)  # 2) foto pendukung yang relevan (tempat/suasana)
                print(f"[foto] slide '{sl.get('heading', '')[:30]}' → subjek '{subject}': "
                      f"{(got[1] + ' · ' + got[2]) if got else 'slide teks'}")
                out.append(got)  # None → slide teks berdesain (lebih baik daripada foto yang salah)
            return out
        flag = (self.cfg.get("desain") or {}).get("foto_dari_berita")
        if kind == "mu_news" or not flag:
            return [fallback] * len(slides) if fallback else None
        players = sorted([p for p in snap.get("players", []) if p.get("code")],
                         key=lambda p: (-len(p["name"]), -p.get("owned", 0)))
        out = []
        for sl in slides:
            found = None
            for text in (sl.get("heading", ""), sl.get("body", "")):
                low = text.lower()
                found = next((p for p in players if re.search(r"(?<!\w)" + re.escape(p["name"].lower()) + r"(?!\w)", low)), None)
                if found:
                    break
            ph = cover_ai.player_photo(found["code"]) if found else None
            out.append((ph, "player", "Foto: Premier League") if ph else fallback)
        return out

    # ---------- tugas ----------
    def post(self, slot: int = 0, kind: str | None = None, topic: str | None = None, draft: bool = False) -> dict:
        if topic and not kind:
            kind = "mu_news"  # perintah bertopik tanpa jenis → berita MU
        kind = self.pick_kind(slot, kind)
        now = datetime.now(TZ)
        stamp = now.strftime("%Y%m%d_%H%M")
        run = {"id": stamp + f"_{kind}", "task": "draft" if draft else "post", "kind": kind, "label": LABELS.get(kind, kind),
               "started": now.isoformat(timespec="seconds"), "steps": [], "error": None}
        if topic:
            run["topic"] = topic[:120]
        print(f"\n=== {self.cfg['brand']['name']} | {stamp} | tugas: {kind}{' (draft)' if draft else ''} ===")
        self._step(run, "manager", f"Shift {now:%H:%M} WIB: {run['label']}" + (f" — topik: {topic}" if topic else ""))
        stage = "scout"
        try:
            scout = Scout(self.cfg)
            snap = scout.fpl_snapshot()
            picks = scout.picks(snap)
            news = []
            if kind == "mu_news":
                used = set(self.state.get("news_used", []))
                news = [n for n in scout.news(limit=80, topic=topic) if n["title"][:80] not in used][:8]
                if news:
                    news[0]["body"] = scout.article(news[0]["link"])
                    self.state["news_used"] = (self.state.get("news_used", []) + [news[0]["title"][:80]])[-60:]
            run["gw"] = snap["gw"]
            print(f"[scout] GW{snap['gw']} · {len(snap['players'])} pemain · {len(news)} berita")
            src = f", {len(news)} berita ({news[0]['source']})" if news else ""
            self._step(run, "scout", f"Data GW{snap['gw']}: {len(snap['players'])} pemain, {len(snap.get('fixtures', []))} laga{src}")

            stage = "writer"
            post = Writer(self.cfg).write(kind, snap, picks, news, topic)
            if post["kind"] != kind:  # writer mengganti jenis konten (mis. AI tidak tersedia)
                kind = post["kind"]; run["kind"] = kind; run["label"] = LABELS.get(kind, kind)
            run["title"] = post["title"]
            run["llm"] = llm.LAST
            print(f"[writer] judul: {post['title']}")
            self._step(run, "writer", f"Naskah \"{post['title']}\" ({llm.LAST})")

            stage = "monetizer"
            money = Monetizer(self.cfg, self.state)
            cta = money.next_cta(kind)
            caption = money.caption(post, cta)
            run["caption"] = caption[:500]
            run["cta"] = cta

            stage = "designer"
            post["kind"] = kind
            cover = cover_ai.get_cover(post["title"], kind, topic)
            if kind.startswith(("fpl", "price", "promo")) and not cover.get("photo"):
                # cover FPL: foto pemain yang dibahas + kartu gaya FUT (data FPL)
                fut = fut_card.build(post, snap)
                if fut:
                    cover.update(cutout=fut["cutout"], card=fut["card"], src="pemain")
            picker = None
            if kind == "mu_news" and news and (self.cfg.get("desain") or {}).get("foto_dari_berita"):
                picker = photos.PhotoPicker(news[0]["link"], news[1:4], snap.get("players"))
                if not cover["photo"]:
                    first = (post.get("slides") or [{}])[0]
                    subject = (post.get("foto") or first.get("foto") or "").strip() or photos.guess_subject(
                        f"{post.get('headline', '')} {post['title']}")
                    got = picker.cover(subject)
                    if got and got[3] == "player":  # foto resmi pemain (latar transparan) → gaya potong
                        cover.update(cutout=got[0], src="pemain", credit=got[1])
                    elif got:
                        cover.update(photo=got[0], src="artikel", credit=got[1], focal=got[2])
            cover_src = cover["src"]
            theme = pick_theme(kind, self.state.get("last_theme"), (self.cfg.get("desain") or {}).get("tema_tetap"))
            self.state["last_theme"] = theme
            out = ROOT / "output" / f"{stamp}_{kind}"
            slide_imgs = self._slide_images(kind, post, snap, cover, picker)
            single = False
            if picker and slide_imgs is not None:
                # Carousel tetap utuh: cover → slide isi (foto orang yang BENAR, atau slide teks berdesain bila fotonya
                # tidak ada) → slide promo/CTA di akhir. Hanya berita yang isinya cuma 1 poin yang jadi 1 gambar.
                n_photo = sum(1 for im in slide_imgs if im)  # foto orang + foto pendukung
                if len(post["slides"][:8]) < 2:
                    single = True
                    self._step(run, "designer", "Isi berita hanya 1 poin → dibuat 1 gambar")
                else:
                    self._step(run, "designer", f"Carousel {len(post['slides'][:8])} slide isi: {n_photo} berfoto, "
                                                f"{len(post['slides'][:8]) - n_photo} slide teks + slide promo di akhir")
            files = Designer(self.cfg).render(post, cta, out, cover, theme, snap.get("gw"), slide_imgs, single=single)
            (out / "caption.txt").write_text(caption)
            run["slides"] = len(files)
            print(f"[designer] {len(files)} slide → {out}")
            self._step(run, "designer", f"{len(files)} slide dirender (tema {theme}" + (f", foto dari {cover_src})" if cover_src else ", poster tipografi)"))
            self._step(run, "monetizer", f"CTA: {cta[:70]}")
            covers = ROOT / "output" / "covers"
            covers.mkdir(parents=True, exist_ok=True)
            shutil.copy(files[0], covers / f"{stamp}.jpg")
            run["cover"] = f"covers/{stamp}.jpg"

            stage = "publisher"
            if draft:
                d = ROOT / "drafts" / "latest"
                shutil.rmtree(d, ignore_errors=True)
                d.mkdir(parents=True)
                for f in files:
                    shutil.copy(f, d / f.name)
                (d / "caption.txt").write_text(caption)
                meta = {k: run.get(k) for k in ("id", "kind", "label", "title", "gw", "topic", "cta", "slides")}
                meta["headings"] = [x.get("heading", "") for x in post["slides"][:5]]
                (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False))
                res = {"facebook": None, "instagram": None, "dry_run": True}
                run.update(res)
                self._step(run, "publisher", "Draft disimpan, menunggu persetujuan admin")
                notify.album("designer", files, f"Draft: {post['title']}\n\n{caption[:700]}")
                notify.say("publisher", "Draft siap. Balas \"Yoga, posting\" untuk menayangkan, atau \"Yoga, batal\".")
            else:
                res = Publisher(self.cfg).publish(files, caption)
                run.update({"facebook": res["facebook"], "instagram": res["instagram"], "dry_run": res["dry_run"]})
                self._step(run, "publisher", "Mode draft: token Meta belum diisi" if res["dry_run"]
                           else "Terposting di Instagram & Facebook")
                notify.album("publisher", files[:1], ("Sudah tayang ✅ " if not res["dry_run"] else "Draft (token Meta kosong) ")
                             + f"\n{post['title']}")
                if kind == "mu_news" and not res["dry_run"]:
                    self._share(files, post, res, run)
        except Exception as e:
            run["error"] = _clean(e)
            self._step(run, stage, f"Gagal: {run['error']}", ok=False)
            notify.say(stage, f"Maaf, gagal: {run['error']}")
            self.state["post_count"] += 1
            self._save_run(run)
            save_state(self.state)
            raise
        self.state["post_count"] += 1
        self.state["log"].append({"date": stamp, "kind": kind, "title": post["title"], **res})
        self._save_run(run)
        save_state(self.state)
        return {"kind": kind, "folder": str(out), **res}

    def publish_draft(self) -> dict:
        d = ROOT / "drafts" / "latest"
        now = datetime.now(TZ)
        if not (d / "meta.json").exists():
            notify.say("publisher", "Tidak ada draft yang menunggu.")
            print("[publisher] tidak ada draft")
            return {}
        meta = json.loads((d / "meta.json").read_text())
        files = sorted(d.glob("slide_*.jpg"))
        caption = (d / "caption.txt").read_text()
        run = {**meta, "id": now.strftime("%Y%m%d_%H%M") + "_" + meta["kind"], "task": "post",
               "started": now.isoformat(timespec="seconds"), "steps": [], "error": None, "caption": caption[:500]}
        self._step(run, "manager", f"Draft disetujui: {meta.get('title', '')}")
        try:
            res = Publisher(self.cfg).publish(files, caption)
        except Exception as e:
            run["error"] = _clean(e)
            self._step(run, "publisher", f"Gagal: {run['error']}", ok=False)
            notify.say("publisher", f"Gagal menayangkan draft: {run['error']}")
            self._save_run(run)
            save_state(self.state)
            raise
        run.update({"facebook": res["facebook"], "instagram": res["instagram"], "dry_run": res["dry_run"]})
        covers = ROOT / "output" / "covers"
        covers.mkdir(parents=True, exist_ok=True)
        stamp = now.strftime("%Y%m%d_%H%M")
        shutil.copy(files[0], covers / f"{stamp}.jpg")
        run["cover"] = f"covers/{stamp}.jpg"
        self._step(run, "publisher", "Draft terposting di Instagram & Facebook" if not res["dry_run"] else "Token Meta kosong, tetap draft")
        notify.say("publisher", "Draft sudah tayang di IG & FB ✅" if not res["dry_run"] else "Token Meta kosong, belum bisa tayang.")
        if meta.get("kind") == "mu_news" and not res["dry_run"]:
            self._share(files, {"title": meta.get("title", ""), "slides": [{"heading": h} for h in meta.get("headings", [])]}, res, run)
        if not res["dry_run"]:
            shutil.rmtree(d, ignore_errors=True)
        self.state["post_count"] += 1
        self.state["log"].append({"date": stamp, "kind": meta["kind"], "title": meta.get("title"), **res})
        self._save_run(run)
        save_state(self.state)
        return res

    def _share(self, files, post: dict, res: dict, run: dict):
        """Bagikan berita MU yang sudah tayang ke grup Telegram & WhatsApp. Gagal di sini tidak membatalkan posting."""
        try:
            links = Publisher(self.cfg).links(res)
            summary = share.share_news(files, post, links, self.cfg)
            self._step(run, "publisher", summary)
        except Exception as e:
            print(f"[share] gagal: {e}")
            self._step(run, "publisher", f"Gagal membagikan ke grup: {_clean(e)}", ok=False)

    def cancel_draft(self):
        shutil.rmtree(ROOT / "drafts" / "latest", ignore_errors=True)
        notify.say("publisher", "Draft dibatalkan 🗑️")

    def analyze(self) -> str:
        now = datetime.now(TZ)
        run = {"id": now.strftime("%Y%m%d_%H%M") + "_analyze", "task": "analyze", "label": "Laporan mingguan",
               "started": now.isoformat(timespec="seconds"), "steps": [], "error": None}
        report = Analyst(self.state).run()
        self._step(run, "analyst", report.splitlines()[0][:120] if report else "Laporan dibuat")
        notify.say("analyst", report[:3500])
        self._save_run(run)
        save_state(self.state)
        print(report)
        return report

    def reply(self) -> int:
        n = Community(self.cfg, self.state).run()
        save_state(self.state)
        print(f"[community] {n} komentar dibalas")
        return n
