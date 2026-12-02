"""SCOUT — Agen Riset.
Mengumpulkan bahan mentah: data FPL resmi (gratis) + judul berita MU dari RSS.
"""
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import requests
from bs4 import BeautifulSoup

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
                "full": f"{p.get('first_name', '')} {p.get('second_name', '')}".strip(),
                "team": teams[p["team"]],
                "pos": ["", "GK", "DEF", "MID", "FWD"][p["element_type"]],
                "price": p["now_cost"] / 10,
                "form": float(p["form"]),
                "points": p["total_points"],
                "goals": p.get("goals_scored", 0),
                "assists": p.get("assists", 0),
                "second": p.get("second_name", ""),
                "owned": float(p["selected_by_percent"]),
                "xgi": float(p.get("expected_goal_involvements", 0) or 0),
                "transfers_in": p["transfers_in_event"],
                "transfers_out": p["transfers_out_event"],
                "is_mu": teams[p["team"]] == "MUN",
                "code": p.get("code"),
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
    def _tribuna(self) -> list[dict]:
        """Ambil judul berita MU dari halaman Tribuna (tanpa menyalin isi)."""
        items = []
        for url in self.cfg.get("tribuna_pages", []):
            try:
                r = requests.get(url, headers=UA, timeout=20)
                r.raise_for_status()
                soup = BeautifulSoup(r.text, "html.parser")
                for a in soup.find_all("a", href=True):
                    href, title = a["href"], " ".join(a.get_text(" ").split())
                    if "/news/" not in href or len(title) < 30 or len(title) > 200:
                        continue
                    if href.startswith("/"):
                        href = "https://tribuna.com" + href
                    items.append({"title": title, "link": href, "source": "Tribuna"})
            except Exception as e:
                print(f"[scout] Tribuna {url} gagal: {e}")
        return items

    def _rss(self) -> list[dict]:
        items = []
        for url in self.cfg.get("news_feeds", []):
            try:
                r = requests.get(url, headers=UA, timeout=20)
                r.raise_for_status()
                root = ET.fromstring(r.content)
                for it in root.iter("item"):
                    title = (it.findtext("title") or "").strip()
                    if title:
                        ts = 0.0
                        try:
                            from email.utils import parsedate_to_datetime
                            ts = parsedate_to_datetime(it.findtext("pubDate") or "").timestamp()
                        except Exception:
                            pass
                        items.append({"title": title, "link": (it.findtext("link") or "").strip(), "ts": ts,
                                      "source": url.split("/")[2].replace("www.", "")})
            except Exception as e:
                print(f"[scout] RSS {url} gagal: {e}")
        items.sort(key=lambda i: i.get("ts", 0), reverse=True)  # berita terbaru dulu dari semua sumber
        return items

    def article(self, url: str, max_chars: int = 2500) -> str:
        """Ambil ringkasan isi artikel (paragraf) untuk bahan tulis ulang."""
        try:
            r = requests.get(url, headers=UA, timeout=20)
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "html.parser")
            meta = soup.find("meta", attrs={"property": "og:description"})
            paras = [" ".join(p.get_text(" ").split()) for p in soup.find_all("p")]
            text = " ".join([meta["content"]] if meta and meta.get("content") else [])
            text += " " + " ".join(p for p in paras if len(p) > 60)
            return text.strip()[:max_chars]
        except Exception as e:
            print(f"[scout] artikel {url} gagal: {e}")
            return ""

    def news(self, limit: int = 8, topic: str | None = None, with_body: int = 0) -> list[dict]:
        items = self._tribuna() + self._rss()   # Tribuna diprioritaskan
        seen, uniq = set(), []
        for i in items:
            k = i["title"].lower()[:60]
            if k not in seen:
                seen.add(k)
                uniq.append(i)
        if topic:  # urutkan berdasarkan kecocokan kata kunci topik
            words = [w for w in topic.lower().split() if len(w) > 2]
            score = lambda i: sum(w in i["title"].lower() for w in words)
            uniq.sort(key=score, reverse=True)
        out = uniq[:limit]
        for i in out[:with_body]:
            i["body"] = self.article(i["link"])
        print(f"[scout] berita: {len(out)} ({sum(i['source']=='Tribuna' for i in out)} dari Tribuna)")
        return out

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
