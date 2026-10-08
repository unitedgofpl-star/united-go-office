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

from office import llm
from office.agents.analyst import Analyst
from office.agents.community import Community
from office.agents.designer import Designer
from office.agents.monetizer import Monetizer, load_state, save_state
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

    # ---------- tugas ----------
    def post(self, slot: int = 0, kind: str | None = None) -> dict:
        kind = self.pick_kind(slot, kind)
        now = datetime.now(TZ)
        stamp = now.strftime("%Y%m%d_%H%M")
        run = {"id": stamp + f"_{kind}", "task": "post", "kind": kind, "label": LABELS.get(kind, kind),
               "started": now.isoformat(timespec="seconds"), "steps": [], "error": None}
        print(f"\n=== {self.cfg['brand']['name']} | {stamp} | tugas: {kind} ===")
        self._step(run, "manager", f"Shift {now:%H:%M} WIB: {run['label']}")
        stage = "scout"
        try:
            scout = Scout(self.cfg)
            snap = scout.fpl_snapshot()
            picks = scout.picks(snap)
            news = scout.news() if kind == "mu_news" else []
            run["gw"] = snap["gw"]
            print(f"[scout] GW{snap['gw']} · {len(snap['players'])} pemain · {len(news)} berita")
            self._step(run, "scout", f"Data GW{snap['gw']}: {len(snap['players'])} pemain, {len(snap.get('fixtures', []))} laga"
                       + (f", {len(news)} berita" if news else ""))

            stage = "writer"
            post = Writer(self.cfg).write(kind, snap, picks, news)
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
            out = ROOT / "output" / f"{stamp}_{kind}"
            files = Designer(self.cfg).render(post, cta, out)
            (out / "caption.txt").write_text(caption)
            run["slides"] = len(files)
            print(f"[designer] {len(files)} slide → {out}")
            self._step(run, "designer", f"{len(files)} slide 1080×1350 dirender")
            self._step(run, "monetizer", f"CTA: {cta[:70]}")
            covers = ROOT / "output" / "covers"
            covers.mkdir(parents=True, exist_ok=True)
            shutil.copy(files[0], covers / f"{stamp}.jpg")
            run["cover"] = f"covers/{stamp}.jpg"

            stage = "publisher"
            res = Publisher(self.cfg).publish(files, caption)
            run.update({"facebook": res["facebook"], "instagram": res["instagram"], "dry_run": res["dry_run"]})
            self._step(run, "publisher", "Mode draft: token Meta belum diisi" if res["dry_run"]
                       else "Terposting di Instagram & Facebook")
        except Exception as e:
            run["error"] = _clean(e)
            self._step(run, stage, f"Gagal: {run['error']}", ok=False)
            self.state["post_count"] += 1
            self._save_run(run)
            save_state(self.state)
            raise
        self.state["post_count"] += 1
        self.state["log"].append({"date": stamp, "kind": kind, "title": post["title"], **res})
        self._save_run(run)
        save_state(self.state)
        return {"kind": kind, "folder": str(out), **res}

    def analyze(self) -> str:
        now = datetime.now(TZ)
        run = {"id": now.strftime("%Y%m%d_%H%M") + "_analyze", "task": "analyze", "label": "Laporan mingguan",
               "started": now.isoformat(timespec="seconds"), "steps": [], "error": None}
        report = Analyst(self.state).run()
        self._step(run, "analyst", report.splitlines()[0][:120] if report else "Laporan dibuat")
        self._save_run(run)
        save_state(self.state)
        print(report)
        return report

    def reply(self) -> int:
        n = Community(self.cfg, self.state).run()
        save_state(self.state)
        print(f"[community] {n} komentar dibalas")
        return n
