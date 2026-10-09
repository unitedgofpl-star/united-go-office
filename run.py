"""Pintu masuk Kantor Virtual United Go.

  python run.py post                         # posting sesuai kalender (slot 0)
  python run.py post --slot 2                # slot ketiga hari ini
  python run.py post --kind mu_news --topic "Amorim"   # konten khusus
  python run.py draft --topic "transfer"     # buat draft, kirim pratinjau ke Telegram
  python run.py publish                      # tayangkan draft terakhir
  python run.py cancel                       # buang draft terakhir
  python run.py analyze                      # laporan performa
  python run.py reply                        # balas komentar (butuh AUTO_REPLY=1)
"""
import argparse

from office.manager import Manager

ap = argparse.ArgumentParser(description="Kantor Virtual AI United Go")
ap.add_argument("task", choices=["post", "draft", "publish", "cancel", "analyze", "reply"])
ap.add_argument("--slot", type=int, default=0)
ap.add_argument("--kind", default=None)
ap.add_argument("--topic", default=None)
a = ap.parse_args()

m = Manager()
kind = a.kind or None
topic = (a.topic or "").strip() or None
if a.task == "post":
    print(m.post(a.slot, kind, topic))
elif a.task == "draft":
    print(m.post(a.slot, kind, topic, draft=True))
elif a.task == "publish":
    print(m.publish_draft())
elif a.task == "cancel":
    m.cancel_draft()
elif a.task == "analyze":
    m.analyze()
else:
    m.reply()
