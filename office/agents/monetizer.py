"""MONETIZER — Agen Bisnis.
Menyisipkan Call-To-Action penghasil uang secara bergiliran ke setiap postingan
(tool FPL → grup premium → affiliate → sponsor), lalu merakit caption final.
"""
import json
from pathlib import Path

STATE = Path(__file__).resolve().parents[2] / "data" / "state.json"


def load_state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {"post_count": 0, "cta_idx": 0, "log": []}


def save_state(st: dict) -> None:
    STATE.parent.mkdir(exist_ok=True)
    st["log"] = st["log"][-200:]
    STATE.write_text(json.dumps(st, indent=1, ensure_ascii=False))


class Monetizer:
    def __init__(self, cfg: dict, state: dict):
        self.m = cfg["monetization"]
        self.brand = cfg["brand"]
        self.state = state

    def next_cta(self, kind: str) -> str:
        ctas = self.m["ctas"]
        if kind == "promo_tool":  # postingan promo selalu pakai CTA tool
            return next(c["text"] for c in ctas if c["type"] == "tool")
        c = ctas[self.state["cta_idx"] % len(ctas)]
        self.state["cta_idx"] += 1
        return c["text"]

    def caption(self, post: dict, cta: str) -> str:
        tags = list(dict.fromkeys(self.brand["hashtags_base"] + post.get("hashtags", [])))[:12]
        parts = [post["caption"].strip()]
        if self.state["post_count"] % max(1, self.m["cta_every_n_posts"]) == 0:
            parts.append(cta)
        parts.append(f"🔗 {self.m['link_in_bio']}")
        parts.append(" ".join(tags))
        return "\n\n".join(parts)
