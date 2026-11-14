/**
 * Bot Telegram "Kantor United Go" — Cloudflare Worker (gratis).
 *
 * Kamu chat ke satu bot, tapi memanggil agen dengan namanya:
 *   "Sari, tulis berita soal Mainoo"   → draft konten bertopik (dikirim balik untuk disetujui)
 *   "Yoga, posting"                    → tayangkan draft terakhir
 *   "Bima, prompt transfer Januari"    → prompt siap-tempel ke ChatGPT Go
 *   "Reza, buat reels soal Mainoo"     → video Reels (draft dulu, dikirim balik untuk disetujui)
 *   (kirim foto)                       → jadi cover postingan berikutnya
 *
 * Variabel (Settings → Variables and Secrets di Cloudflare):
 *   TELEGRAM_BOT_TOKEN  (secret)  token dari @BotFather
 *   TELEGRAM_SECRET     (secret)  kata sandi bebas, mis. united-go-rahasia-123
 *   GH_TOKEN            (secret)  token GitHub: repo united-go-office, Actions + Contents read/write
 *   GH_REPO             (text)    unitedgofpl-star/united-go-office
 *   OWNER_CHAT_ID       (text)    ID chat Telegram-mu (bot akan memberitahu saat pertama chat)
 *   MARKAS_URL          (text)    https://unitedgofpl-star.github.io/united-go-markas
 */

const AGENTS = {
  raka:  { emoji: "👔", role: "Manajer" },
  dimas: { emoji: "🔭", role: "Scout · Riset" },
  sari:  { emoji: "✍️", role: "Copywriter" },
  bima:  { emoji: "🎨", role: "Desainer" },
  tari:  { emoji: "💰", role: "Monetizer" },
  yoga:  { emoji: "📲", role: "Publisher" },
  nadia: { emoji: "📊", role: "Analyst" },
  fajar: { emoji: "💬", role: "Komunitas" },
  reza:  { emoji: "🎬", role: "Video Reels" },
};
const KINDS = [
  [/polling|debat|voting|vote/, "engagement_poll"],
  [/kapten|captain/, "fpl_captain"], [/differential|diferensial/, "fpl_differential"],
  [/harga|price/, "price_watch"], [/fixture|jadwal laga|preview/, "fixture_preview"],
  [/promo|squad hack|tool/, "promo_tool"],
  [/berita|news|kabar|rumor|transfer/, "mu_news"],
];
const LABEL = { fpl_captain: "Kapten FPL", fpl_differential: "Differential FPL", price_watch: "Price Watch",
  fixture_preview: "Preview Fixture", mu_news: "Berita MU", engagement_poll: "Polling Debat", promo_tool: "Promo FPL Squad Hack" };

const HELP = `🏢 *Kantor United Go* — panggil agen dengan namanya:

👔 *Raka* — "Raka, status" · "Raka, jadwal" · "Raka, posting sekarang"
🔭 *Dimas* — "Dimas, berita Mainoo" (cari & siapkan draft berita)
✍️ *Sari* — "Sari, tulis <topik/arahan>" (draft dulu, tidak langsung tayang)
🎨 *Bima* — "Bima, prompt <topik>" (prompt untuk ChatGPT Go)
📸 *Kirim foto* = cover berikutnya. Tulis keterangan "potong" agar pemain dipotong gaya poster. Bisa sekalian perintah: "potong, Sari tulis berita soal Mainoo"
💰 *Tari* — "Tari, cta" (info CTA & link cuan)
📲 *Yoga* — "Yoga, posting" (tayangkan draft) · "Yoga, batal" · "Yoga, langsung <topik>"
📊 *Nadia* — "Nadia, laporan"
💬 *Fajar* — "Fajar, balas komentar"
🎬 *Reza* — "Reza, buat reels" · "Reza, buat reels soal Mainoo" (draft dulu) · "Reza, posting" · "Reza, batal" · "Reza, langsung <topik>"

Jenis konten yang dikenali: kapten, differential, harga, fixture, polling, promo, berita.`;

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (req.method === "GET" && url.pathname === "/setup") return setup(url, env);
    if (req.method === "GET") return new Response("Bot Kantor United Go aktif ✅");
    if (url.pathname !== "/tg") return new Response("not found", { status: 404 });
    if (req.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.TELEGRAM_SECRET)
      return new Response("forbidden", { status: 403 });
    const upd = await req.json().catch(() => ({}));
    const msg = upd.message || upd.edited_message;
    if (!msg) return ok();
    const chat = String(msg.chat.id);
    if (!env.OWNER_CHAT_ID || chat !== String(env.OWNER_CHAT_ID)) {
      await send(env, chat, `🔒 Bot ini privat.\nID chat kamu: \`${chat}\`\nIsi angka ini ke variabel OWNER_CHAT_ID di Cloudflare (dan TELEGRAM_CHAT_ID di GitHub).`);
      return ok();
    }
    try { await handle(env, chat, msg); }
    catch (e) { await send(env, chat, `⚠️ Error: ${String(e.message || e).slice(0, 300)}`); }
    return ok();
  },
};

/* ---------------- logika perintah (bisa dites tanpa Telegram) ---------------- */
export function parse(text) {
  const t = (text || "").trim();
  const m = t.match(/^\/?(raka|dimas|sari|bima|tari|yoga|nadia|fajar|reza)\b[\s,:.!-]*(.*)$/is);
  const agent = m ? m[1].toLowerCase() : null;
  const rest = (m ? m[2] : t).trim();
  const low = rest.toLowerCase();
  const kind = (KINDS.find(([re]) => re.test(low)) || [])[1] || null;
  let topic = rest, prev;
  do { prev = topic; topic = topic.replace(/^(tolong|tulis|buat(kan)?|bikin(kan)?|berita|cari(kan)?|langsung|sekarang|posting|draft|prompt|soal|tentang|konten|dong|ya|video|reels?)\b[\s:,-]*/i, "").trim(); } while (topic !== prev);
  if (!agent || /^\/?(start|help|menu|bantuan)$/i.test(t)) return { action: "help" };
  switch (agent) {
    case "raka":
      if (/status|kabar|laporan terakhir/.test(low)) return { agent, action: "status" };
      if (/jadwal/.test(low)) return { agent, action: "schedule" };
      if (/posting|kerja|jalan/.test(low)) return { agent, action: "dispatch", task: "post", kind, topic: kind ? "" : topic };
      return { agent, action: "help" };
    case "dimas":
      return { agent, action: "dispatch", task: "draft", kind: kind || "mu_news", topic };
    case "sari":
      return { agent, action: "dispatch", task: "draft", kind: kind || (topic ? "mu_news" : null), topic };
    case "bima":
      return { agent, action: "prompt", topic: topic || "Manchester United minggu ini" };
    case "tari":
      return { agent, action: "cta" };
    case "yoga":
      if (/batal|hapus|cancel/.test(low)) return { agent, action: "dispatch", task: "cancel" };
      if (/langsung|sekarang/.test(low)) return { agent, action: "dispatch", task: "post", kind: kind || (topic ? "mu_news" : null), topic };
      if (/posting|tayang|ok|setuju|gas|acc/.test(low)) return { agent, action: "dispatch", task: "publish" };
      return { agent, action: "help" };
    case "nadia":
      return { agent, action: "dispatch", task: "analyze" };
    case "fajar":
      return { agent, action: "dispatch", task: "reply" };
    case "reza":
      if (/batal|hapus|cancel/.test(low)) return { agent, action: "reels", tugas: "batal", topic: "", mode: "" };
      if (/langsung|sekarang/.test(low)) return { agent, action: "reels", tugas: "buat", topic, mode: "langsung" };
      if (/^(posting|tayang|ok|oke|setuju|gas|acc)\b/.test(low)) return { agent, action: "reels", tugas: "posting", topic: "", mode: "" };
      return { agent, action: "reels", tugas: "buat", topic, mode: "draft" };
  }
  return { action: "help" };
}

export function chatgptPrompt(topic) {
  return `Buatkan gambar untuk cover Instagram ukuran 1080x1350 (rasio 4:5) akun fans Manchester United "United Go" dengan tema: "${topic}". ` +
    "Poster olahraga gaya desain grafis sepak bola modern: pencahayaan stadion dramatis, sinar lampu, efek halftone, " +
    "warna merah tua, hitam dan aksen kuning, komposisi potret 4:5 dengan ruang kosong di sepertiga bawah untuk judul. " +
    "Tanpa teks, tanpa logo klub, tanpa watermark.";
}

const REPLY = {
  draft: (p) => `Siap! Aku kerjakan draft ${LABEL[p.kind] || "konten"}${p.topic ? ` soal "${p.topic}"` : ""}. Pratinjau carousel aku kirim ke sini ±3 menit lagi.`,
  post: (p) => `Oke, langsung tayang ${LABEL[p.kind] || "sesuai jadwal hari ini"}${p.topic ? ` soal "${p.topic}"` : ""}. ±3 menit.`,
  publish: () => "Siap, draft terakhir aku tayangkan ke IG & Facebook.",
  cancel: () => "Oke, draft aku buang.",
  analyze: () => "Siap, laporan performa sedang aku hitung.",
  reply: () => "Siap, aku cek komentar terbaru (pastikan AUTO_REPLY=1 di GitHub).",
};

async function handle(env, chat, msg) {
  // foto (atau file gambar) → cover berikutnya
  const photo = msg.photo ? msg.photo[msg.photo.length - 1] : (msg.document && /^image\//.test(msg.document.mime_type || "") ? msg.document : null);
  if (photo) {
    const cap = msg.caption || "";
    const potong = /\b(potong|cutout)\b/i.test(cap);
    await saveCover(env, photo.file_id, potong ? "cover_potong.jpg" : "cover.jpg");
    const gaya = potong ? "pemainnya aku potong dari latar (gaya poster)" : "aku pakai sebagai foto penuh";
    const p = parse(cap.replace(/\b(potong|cutout)\b/ig, "").replace(/^[\s,.:;-]+/, ""));
    if (p.action === "dispatch") {
      await dispatch(env, p.task, p.kind || "", p.topic || "");
      return say(env, chat, "bima", `Foto diterima ✅ ${gaya}. ` + (REPLY[p.task] || (() => ""))(p));
    }
    return say(env, chat, "bima", `Foto diterima ✅ ${gaya} untuk postingan berikutnya.\nMau langsung dibuatkan? Ketik: "Sari, tulis <topik>"\nTips: kirim foto dengan keterangan "potong, Sari tulis berita soal Mainoo" biar sekali jalan.`);
  }
  const p = parse(msg.text || msg.caption || "");
  if (p.action === "help") return send(env, chat, HELP);
  if (p.action === "prompt")
    return say(env, chat, "bima", `Salin prompt ini ke ChatGPT Go, lalu kirim gambarnya ke sini:\n\n${chatgptPrompt(p.topic)}`);
  if (p.action === "cta")
    return say(env, chat, "tari", "CTA berputar otomatis: FPL Squad Hack → Grup Premium → Affiliate → Sponsor. Ubah teks & link bio di config.yaml bagian monetization.");
  if (p.action === "schedule")
    return say(env, chat, "raka", "Jadwal harian (WIB): 08:00 berita MU · 12:00 FPL · 16:00 berita MU · 18:00 Reels (Reza) · 19:00 FPL/engagement · Senin 09:00 laporan.");
  if (p.action === "status") return say(env, chat, "raka", await status(env));
  if (p.action === "reels") {
    await dispatchReels(env, p.tugas, p.topic || "", p.mode || "");
    const t = { buat: `Siap! Aku bikin video Reels${p.topic ? ` soal "${p.topic}"` : " dari berita MU terbaru"}. ` +
                  (p.mode === "langsung" ? "Langsung tayang, ±8 menit." : "Videonya aku kirim ke sini ±8 menit lagi untuk dicek dulu."),
                posting: "Siap, draft reels aku tayangkan ke IG & Facebook Reels (±5 menit).",
                batal: "Oke, draft reels aku buang." }[p.tugas];
    return say(env, chat, "reza", t);
  }
  if (p.action === "dispatch") {
    await dispatch(env, p.task, p.kind || "", p.topic || "");
    return say(env, chat, p.agent, (REPLY[p.task] || (() => "Siap!"))(p));
  }
}

/* ---------------- integrasi ---------------- */
async function dispatch(env, task, kind, topic) {
  const r = await fetch(`https://api.github.com/repos/${env.GH_REPO}/actions/workflows/office.yml/dispatches`, {
    method: "POST",
    headers: { Authorization: `Bearer ${env.GH_TOKEN}`, Accept: "application/vnd.github+json", "User-Agent": "united-go-bot" },
    body: JSON.stringify({ ref: "main", inputs: { task, kind, topic: topic.slice(0, 200) } }),
  });
  if (r.status !== 204) throw new Error(`GitHub menolak (${r.status}): ${(await r.text()).slice(0, 200)}`);
}

async function dispatchReels(env, tugas, topik, mode) {
  const r = await fetch(`https://api.github.com/repos/${env.GH_REPO}/actions/workflows/reels.yml/dispatches`, {
    method: "POST",
    headers: { Authorization: `Bearer ${env.GH_TOKEN}`, Accept: "application/vnd.github+json", "User-Agent": "united-go-bot" },
    body: JSON.stringify({ ref: "main", inputs: { tugas, topik: topik.slice(0, 200), mode } }),
  });
  if (r.status === 404) throw new Error("File jadwal Reza (.github/workflows/reels.yml) belum ada di repo GitHub.");
  if (r.status !== 204) throw new Error(`GitHub menolak (${r.status}): ${(await r.text()).slice(0, 200)}`);
}

async function saveCover(env, fileId, name = "cover.jpg") {
  const f = await tg(env, "getFile", { file_id: fileId });
  const img = await fetch(`https://api.telegram.org/file/bot${env.TELEGRAM_BOT_TOKEN}/${f.result.file_path}`);
  const buf = new Uint8Array(await img.arrayBuffer());
  let bin = ""; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
  const api = `https://api.github.com/repos/${env.GH_REPO}/contents/inbox/${name}`;
  const h = { Authorization: `Bearer ${env.GH_TOKEN}`, Accept: "application/vnd.github+json", "User-Agent": "united-go-bot" };
  const old = await fetch(api, { headers: h });
  const sha = old.ok ? (await old.json()).sha : undefined;
  const r = await fetch(api, { method: "PUT", headers: h, body: JSON.stringify({ message: "cover dari Telegram", content: btoa(bin), sha }) });
  if (!r.ok) throw new Error(`Gagal simpan cover ke GitHub (${r.status})`);
}

async function status(env) {
  if (!env.MARKAS_URL) return "MARKAS_URL belum diisi.";
  const r = await fetch(`${env.MARKAS_URL}/status.json?t=${Date.now()}`);
  if (!r.ok) return "Belum ada status tercatat.";
  const d = await r.json(); const run = d.runs[d.runs.length - 1];
  const tag = run.error ? `❌ ${run.error}` : run.task === "draft" ? "📝 draft menunggu persetujuan" : run.dry_run ? "📝 draft" : "✅ tayang di IG & FB";
  return `Shift terakhir: ${run.label} — "${run.title || "-"}"\n${tag}\nAI: ${run.llm || "-"} · ${run.slides || 0} slide\nMarkas: ${env.MARKAS_URL}`;
}

async function setup(url, env) {
  const r = await tg(env, "setWebhook", { url: `${url.origin}/tg`, secret_token: env.TELEGRAM_SECRET, allowed_updates: ["message"] });
  return new Response(r.ok ? "Webhook terpasang ✅ Sekarang chat bot-mu di Telegram." : `Gagal: ${JSON.stringify(r)}`,
    { headers: { "content-type": "text/plain; charset=utf-8" } });
}

async function tg(env, method, body) {
  const r = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${method}`,
    { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  return r.json();
}
const say = (env, chat, agent, text) => send(env, chat, `${AGENTS[agent].emoji} *${agent[0].toUpperCase() + agent.slice(1)}*: ${text}`);
async function send(env, chat, text) {
  const r = await tg(env, "sendMessage", { chat_id: chat, text, parse_mode: "Markdown", disable_web_page_preview: true });
  if (!r.ok) await tg(env, "sendMessage", { chat_id: chat, text: text.replace(/[*_`]/g, "") }); // cadangan bila Markdown gagal
}
const ok = () => new Response("ok");
