"""Data laga Manchester United dari API resmi Fantasy Premier League (gratis, akurat).

Dipakai Reza untuk kartu grafis video ala kanal berita bola:
  • kartu FULL-TIME (skor laga terakhir + logo klub)
  • daftar hasil 5 laga terakhir (form)
  • laga berikutnya
Skor TIDAK pernah dikarang AI — selalu dari API ini.
"""
from datetime import datetime, timedelta, timezone

import requests

UA = {"User-Agent": "Mozilla/5.0 (UnitedGo bot)"}
CREST = "https://resources.premierleague.com/premierleague/badges/100/t{code}.png"


def _get(cfg: dict, path: str):
    for base in (cfg["fpl"]["api_base"], cfg["fpl"].get("proxy_base")):
        if not base:
            continue
        try:
            r = requests.get(f"{base}/{path}", headers=UA, timeout=25)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            print(f"[laga] {base}/{path} gagal: {e}")
    return None


def mu_matches(cfg: dict) -> dict | None:
    boot = _get(cfg, "bootstrap-static/")
    fixtures = _get(cfg, "fixtures/")
    if not boot or not fixtures:
        return None
    teams = {t["id"]: t for t in boot["teams"]}
    mu = next((t for t in boot["teams"] if t["short_name"] == "MUN" or t["name"] in ("Man Utd", "Manchester United")), None)
    if not mu:
        return None

    def side(tid, score):
        t = teams[tid]
        return {"id": tid, "name": t["name"], "short": t["short_name"], "crest": CREST.format(code=t["code"]), "score": score}

    done, nxt = [], None
    for f in sorted(fixtures, key=lambda x: x.get("kickoff_time") or ""):
        if mu["id"] not in (f["team_h"], f["team_a"]) or not f.get("kickoff_time"):
            continue
        ko = datetime.fromisoformat(f["kickoff_time"].replace("Z", "+00:00"))
        row = {"home": side(f["team_h"], f.get("team_h_score")), "away": side(f["team_a"], f.get("team_a_score")),
               "kickoff": ko.isoformat(), "gw": f.get("event")}
        if f.get("finished") or f.get("finished_provisional"):
            hs, as_ = f.get("team_h_score"), f.get("team_a_score")
            if hs is None or as_ is None:
                continue
            mine, theirs = (hs, as_) if f["team_h"] == mu["id"] else (as_, hs)
            row["res"] = "W" if mine > theirs else "D" if mine == theirs else "L"
            done.append(row)
        elif nxt is None:
            nxt = row
    last = done[-1] if done else None
    recent = bool(last and datetime.now(timezone.utc) - datetime.fromisoformat(last["kickoff"]) < timedelta(days=4))
    return {"last": last, "last_recent": recent, "form": done[-5:][::-1], "next": nxt, "mu": mu["name"]}


def describe(m: dict | None) -> str:
    """Ringkasan data untuk AI penulis naskah (agar tidak mengarang skor)."""
    if not m:
        return ""
    out = []
    if m.get("last"):
        L = m["last"]
        out.append(f"Laga terakhir (Premier League GW{L['gw']}): {L['home']['name']} {L['home']['score']}-{L['away']['score']} "
                   f"{L['away']['name']} ({'baru saja' if m['last_recent'] else 'sudah lewat beberapa hari'}).")
    if m.get("form"):
        out.append("5 hasil terakhir MU (terbaru dulu): " + ", ".join(
            f"{r['home']['short']} {r['home']['score']}-{r['away']['score']} {r['away']['short']} ({r['res']})" for r in m["form"]))
    if m.get("next"):
        n = m["next"]
        out.append(f"Laga berikutnya: {n['home']['name']} vs {n['away']['name']} (GW{n['gw']}).")
    return "\n".join(out)


def player_card(cfg: dict, name: str) -> dict | None:
    """Statistik musim ini untuk kartu profil pemain (Premier League, data FPL resmi). Nama harus cocok penuh."""
    import re
    import unicodedata

    def toks(t):
        t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
        return {w for w in re.split(r"[^a-z]+", t) if len(w) > 2}

    want = toks(name)
    if not want:
        return None
    boot = _get(cfg, "bootstrap-static/")
    if not boot:
        return None
    teams = {t["id"]: t for t in boot["teams"]}
    best = None
    for p in boot["elements"]:
        full = toks(f"{p.get('first_name', '')} {p.get('second_name', '')} {p.get('web_name', '')}")
        if want <= full and (best is None or p["total_points"] > best["total_points"]):
            best = p
    if not best:
        return None
    t = teams[best["team"]]
    pos = ["", "KIPER", "BEK", "GELANDANG", "PENYERANG"][best["element_type"]]
    stats = [("Gol", best["goals_scored"]), ("Assist", best["assists"]), ("Main", best.get("starts", 0) or round(best["minutes"] / 90)),
             ("Poin FPL", best["total_points"])]
    if best["element_type"] == 1:
        stats = [("Clean sheet", best["clean_sheets"]), ("Penyelamatan", best["saves"]), ("Main", best.get("starts", 0)), ("Poin FPL", best["total_points"])]
    return {"name": best["web_name"], "pos": pos, "photo_code": best.get("code"),
            "team": {"short": t["short_name"], "name": t["name"], "crest": CREST.format(code=t["code"])},
            "stats": [{"label": k, "value": str(v)} for k, v in stats]}
