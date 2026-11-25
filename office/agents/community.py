"""COMMUNITY — Agen Admin Komentar (opsional, aktifkan dengan AUTO_REPLY=1).
Membalas komentar baru di postingan IG terbaru dengan ramah, maksimal N balasan
per jalan supaya tidak terdeteksi spam. Komentar kasar/negatif dilewati.
"""
import os

import requests

from office import llm

GV = os.getenv("META_GRAPH_VERSION", "v23.0")
G = f"https://graph.facebook.com/{GV}"
MAX_REPLIES = int(os.getenv("MAX_REPLIES", "15"))


class Community:
    def __init__(self, cfg: dict, state: dict):
        self.cfg, self.state = cfg, state
        from office.meta_token import page_token
        self.token = page_token(os.getenv("META_PAGE_TOKEN"), os.getenv("META_PAGE_ID")) or None
        self.ig = os.getenv("META_IG_USER_ID")
        self.state.setdefault("replied", [])

    def run(self) -> int:
        if os.getenv("AUTO_REPLY") != "1" or not (self.token and self.ig):
            return 0
        done = 0
        media = requests.get(f"{G}/{self.ig}/media", params={"fields": "id,caption", "limit": 5,
                                                              "access_token": self.token}, timeout=30).json()
        for m in media.get("data", []):
            comments = requests.get(f"{G}/{m['id']}/comments", params={"fields": "id,text,username,replies{id}",
                                                                       "access_token": self.token}, timeout=30).json()
            for c in comments.get("data", []):
                if done >= MAX_REPLIES:
                    return done
                if c["id"] in self.state["replied"] or c.get("replies"):
                    continue
                reply = llm.ask(
                    f"Postingan: {(m.get('caption') or '')[:300]}\nKomentar @{c.get('username')}: {c['text']}\n"
                    "Tulis balasan singkat (max 20 kata), ramah, gaya admin fans MU. Kalau komentar kasar, "
                    "spam, atau sensitif, balas persis: SKIP",
                    system="Kamu admin akun bola United Go.", fallback="SKIP")
                if reply.strip().upper().startswith("SKIP"):
                    self.state["replied"].append(c["id"])
                    continue
                requests.post(f"{G}/{c['id']}/replies", data={"message": reply, "access_token": self.token}, timeout=30)
                self.state["replied"].append(c["id"])
                done += 1
        self.state["replied"] = self.state["replied"][-1000:]
        return done
