"""Pintu masuk agen Reza (video Reels).

  python reels_run.py buat [--topik "Mainoo"] [--mode draft|langsung]
  python reels_run.py posting      # tayangkan draft reels
  python reels_run.py batal        # buang draft reels
"""
import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from office.agents import reels  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tugas", choices=["buat", "posting", "batal"])
    ap.add_argument("--topik", default="")
    ap.add_argument("--mode", default="", choices=["", "draft", "langsung"])
    ap.add_argument("--ke", default="0", help="format: 0 otomatis · 1 berita terbaru · 2 laga & data · 3 transfer & opini")
    a = ap.parse_args()
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    try:
        if a.tugas == "buat":
            ke = int(a.ke) if str(a.ke).isdigit() and int(a.ke) in (0, 1, 2, 3) else 0  # 0 = otomatis
            reels.make(cfg, a.topik.strip() or None, a.mode or None, ke)
        elif a.tugas == "posting":
            reels.publish_draft()
        else:
            reels.cancel_draft()
    except Exception as e:
        reels.run_fail(e)  # tetap tercatat di Markas 3D sebagai error
        reels.say(f"Maaf, gagal: {reels._clean(e)}")
        raise


if __name__ == "__main__":
    main()
