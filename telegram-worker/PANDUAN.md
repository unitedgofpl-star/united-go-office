# Bot Telegram Kantor United Go

1. Telegram → chat @BotFather → /newbot → nama "Kantor United Go" → simpan TOKEN.
2. dash.cloudflare.com → Workers & Pages → Create → Worker → nama `united-go-bot` → Deploy
   → Edit code → hapus isi, tempel worker.js → Deploy.
3. Worker → Settings → Variables and Secrets, tambahkan:
   - TELEGRAM_BOT_TOKEN (Secret) = token BotFather
   - TELEGRAM_SECRET (Secret)    = kata sandi bebas, mis. ugo-rahasia-2026
   - GH_TOKEN (Secret)           = token GitHub (repo united-go-office: Actions + Contents = Read and write)
   - GH_REPO (Text)              = unitedgofpl-star/united-go-office
   - MARKAS_URL (Text)           = https://unitedgofpl-star.github.io/united-go-markas
   - OWNER_CHAT_ID (Text)        = (isi setelah langkah 5)
4. Buka https://united-go-bot.<akunmu>.workers.dev/setup → harus muncul "Webhook terpasang".
5. Chat bot-mu di Telegram → bot membalas "ID chat kamu: 123..." → isi ke OWNER_CHAT_ID.
6. GitHub repo united-go-office → Settings → Secrets: TELEGRAM_BOT_TOKEN; Variables: TELEGRAM_CHAT_ID = ID yang sama.
7. Ketik "menu" di Telegram.
