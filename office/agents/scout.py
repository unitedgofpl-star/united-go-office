"""SCOUT — Agen Riset.
Mengumpulkan bahan mentah: data FPL resmi (gratis) + judul berita MU dari RSS.
"""
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

UA = {"User-Agent": "Mozilla/5.0 (UnitedGoOffice/1.0)"}
SAMPLE = Path(__file__).resolve().parents[2] / "data" / "sample_fpl.json"


class Scout:
    def __init__(self, cfg: dict):
        self.cfg = cfg

    # ---------- FPL ----------
    def _get(self, path: str):
        for base in (self.cfg["fpl"]["api_base"], self.cfg["fpl"].get("proxy_base")):
            if not base:
                continue
            try:
                r = requests.get(f"{base}/{path}", headers=UA, timeout=25)
                r.raise_for_status()
                return r.json()
            except Exception as e:
                print(f"[scout] {base}/{path} gagal: {e}")
        return None

    def fpl_snapshot(self) -> dict:
        boot = self._get("bootstrap-static/")
        fixtures = self._get("fixtures/?future=1")
        if not boot:
            print("[scout] Pakai data contoh (offline)")
            return json.loads(SAMPLE.read_text())

        teams = {t["id"]: t["short_name"] for t in boot["teams"]}
        next_gw = next((e for e in boot["events"] if e["is_next"]), boot["events"][-1])
        players = []
        for p in boot["elements"]:
            if p["status"] != "a" or p["minutes"] < 90:
                continue
            players.append({
                "name": p["web_name"],
                "team": teams[p["team"]],
                "pos": ["", "GK", "DEF", "MID", "FWD"][p["element_type"]],
                "price": p["now_cost"] / 10,
                "form": float(p["form"]),
                "points": p["total_points"],
                "owned": float(p["selected_by_percent"]),
                "xgi": float(p.get("expected_goal_involvements", 0) or 0),
                "transfers_in": p["transfers_in_event"],
                "transfers_out": p["transfers_out_event"],
                "is_mu": teams[p["team"]] == "MUN",
            })
        upcoming = []
        for f in (fixtures or []):
            if f.get("event") == next_gw["id"]:
                upcoming.append({
                    "home": teams[f["team_h"]], "away": teams[f["team_a"]],
                    "h_diff": f["team_h_difficulty"], "a_diff": f["team_a_difficulty"],
                    "kickoff": f["kickoff_time"],
                })
        return {"gw": next_gw["id"], "deadline": next_gw["deadline_time"],
                "players": players, "fixtures": upcoming}

    # ---------- Berita ----------
    def news(self, limit: int = 8) -> list[dict]:
        items = []
        for url in self.cfg.get("news_feeds", []):
            try:
                r = requests.get(url, headers=UA, timeout=20)
                r.raise_for_status()
                root = ET.fromstring(r.content)
                for it in root.iter("item"):
                    title = (it.findtext("title") or "").strip()
                    if title:
                        items.append({"title": title, "link": (it.findtext("link") or "").strip(),
                                      "source": url.split("/")[2]})
            except Exception as e:
                print(f"[scout] RSS {url} gagal: {e}")
        seen, uniq = set(), []
        for i in items:
            k = i["title"].lower()[:60]
            if k not in seen:
                seen.add(k)
                uniq.append(i)
        return uniq[:limit]

    # ---------- Analisis cepat ----------
    @staticmethod
    def picks(snap: dict) -> dict:
        ps = snap["players"]
        captain = sorted(ps, key=lambda p: (p["form"] * 2 + p["xgi"]), reverse=True)[:5]
        diff = sorted([p for p in ps if p["owned"] < 10], key=lambda p: p["form"], reverse=True)[:5]
        risers = sorted(ps, key=lambda p: p["transfers_in"] - p["transfers_out"], reverse=True)[:5]
        fallers = sorted(ps, key=lambda p: p["transfers_in"] - p["transfers_out"])[:5]
        mu = sorted([p for p in ps if p["is_mu"]], key=lambda p: p["form"], reverse=True)[:5]
        return {"captain": captain, "differential": diff, "risers": risers, "fallers": fallers, "mu": mu}
