"""ANALYST — Agen Data & Evaluasi.
Menarik statistik postingan IG, menilai jenis konten mana yang paling laku,
lalu menyimpan bobot yang dipakai Manager untuk mengatur kalender berikutnya.
"""
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import requests

GV = os.getenv("META_GRAPH_VERSION", "v23.0")
REPORT = Path(__file__).resolve().parents[2] / "output" / "laporan_mingguan.md"


class Analyst:
    def __init__(self, state: dict):
        self.state = state
        from office.meta_token import page_token
        self.token = page_token(os.getenv("META_PAGE_TOKEN"), os.getenv("META_PAGE_ID")) or None

    def _metrics(self, media_id: str) -> dict | None:
        base = f"https://graph.facebook.com/{GV}/{media_id}"
        try:
            m = requests.get(base, params={"fields": "like_count,comments_count", "access_token": self.token}, timeout=30).json()
            ins = requests.get(f"{base}/insights", params={"metric": "reach,saved,shares", "access_token": self.token}, timeout=30).json()
            vals = {d["name"]: d["values"][0]["value"] for d in ins.get("data", [])}
            score = m.get("like_count", 0) + 3 * m.get("comments_count", 0) + 4 * vals.get("saved", 0) + 5 * vals.get("shares", 0)
            return {"likes": m.get("like_count", 0), "comments": m.get("comments_count", 0), **vals, "score": score}
        except Exception as e:
            print(f"[analyst] gagal ambil metrik {media_id}: {e}")
            return None

    def run(self) -> str:
        if not self.token:
            return "Analyst dilewati: token Meta belum diisi."
        by_kind = defaultdict(list)
        rows = []
        for entry in self.state["log"][-40:]:
            ig = entry.get("instagram")
            if not ig:
                continue
            m = self._metrics(ig)
            if m:
                entry["metrics"] = m
                by_kind[entry["kind"]].append(m["score"])
                rows.append((entry["date"], entry["kind"], m))
        if not by_kind:
            return "Belum ada data postingan untuk dianalisis."

        avg = {k: sum(v) / len(v) for k, v in by_kind.items()}
        overall = sum(avg.values()) / len(avg)
        self.state["weights"] = {k: round(v / overall, 2) for k, v in avg.items() if len(by_kind[k]) >= 3}

        lines = [f"# Laporan Analyst United Go — {datetime.now(timezone.utc):%d %b %Y}", "",
                 "| Jenis konten | Jumlah | Skor rata-rata | Indeks |", "|---|---|---|---|"]
        for k, v in sorted(avg.items(), key=lambda x: -x[1]):
            lines.append(f"| {k} | {len(by_kind[k])} | {v:.0f} | {v/overall:.2f}x |")
        best = max(avg, key=avg.get)
        worst = min(avg, key=avg.get)
        lines += ["", f"**Paling laku:** `{best}` · **Paling lemah:** `{worst}`",
                  "Skor = like + 3×komentar + 4×simpan + 5×share. Konten berindeks < 0,5 (min. 3 posting) "
                  "otomatis diganti Manager dengan konten terbaik."]
        REPORT.parent.mkdir(exist_ok=True)
        REPORT.write_text("\n".join(lines))
        return "\n".join(lines)
