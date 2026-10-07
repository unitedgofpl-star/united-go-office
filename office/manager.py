"""MANAGER — Kepala Kantor.
Membaca kalender, membagi tugas ke tiap agen, dan mencatat hasilnya.
"""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from office.agents.analyst import Analyst
from office.agents.community import Community
from office.agents.designer import Designer
from office.agents.monetizer import Monetizer, load_state, save_state
from office.agents.publisher import Publisher
from office.agents.scout import Scout
from office.agents.writer import Writer

ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo("Asia/Jakarta")  # audiens mayoritas WIB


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

    def post(self, slot: int = 0, kind: str | None = None) -> dict:
        kind = self.pick_kind(slot, kind)
        stamp = datetime.now(TZ).strftime("%Y%m%d_%H%M")
        print(f"\n=== {self.cfg['brand']['name']} | {stamp} | tugas: {kind} ===")

        scout = Scout(self.cfg)
        snap = scout.fpl_snapshot()
        picks = scout.picks(snap)
        news = scout.news() if kind == "mu_news" else []
        print(f"[scout] GW{snap['gw']} · {len(snap['players'])} pemain · {len(news)} berita")

        post = Writer(self.cfg).write(kind, snap, picks, news)
        print(f"[writer] judul: {post['title']}")

        money = Monetizer(self.cfg, self.state)
        cta = money.next_cta(kind)
        caption = money.caption(post, cta)

        out = ROOT / "output" / f"{stamp}_{kind}"
        files = Designer(self.cfg).render(post, cta, out)
        (out / "caption.txt").write_text(caption)
        print(f"[designer] {len(files)} slide → {out}")

        res = Publisher(self.cfg).publish(files, caption)
        self.state["post_count"] += 1
        self.state["log"].append({"date": stamp, "kind": kind, "title": post["title"], **res})
        save_state(self.state)
        return {"kind": kind, "folder": str(out), **res}

    def analyze(self) -> str:
        report = Analyst(self.state).run()
        save_state(self.state)
        print(report)
        return report

    def reply(self) -> int:
        n = Community(self.cfg, self.state).run()
        save_state(self.state)
        print(f"[community] {n} komentar dibalas")
        return n
