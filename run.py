"""Pintu masuk Kantor Virtual United Go.

  python run.py post              # posting slot 0 sesuai kalender hari ini
  python run.py post --slot 1     # posting slot kedua
  python run.py post --kind fpl_captain   # paksa jenis konten tertentu
  python run.py analyze           # laporan performa + atur ulang strategi
  python run.py reply             # balas komentar (butuh AUTO_REPLY=1)
"""
import argparse

from office.manager import Manager

ap = argparse.ArgumentParser(description="Kantor Virtual AI United Go")
ap.add_argument("task", choices=["post", "analyze", "reply"])
ap.add_argument("--slot", type=int, default=0)
ap.add_argument("--kind", default=None)
a = ap.parse_args()

m = Manager()
if a.task == "post":
    print(m.post(a.slot, a.kind))
elif a.task == "analyze":
    m.analyze()
else:
    m.reply()
