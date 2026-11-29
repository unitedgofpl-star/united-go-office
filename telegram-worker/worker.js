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
 *
 * Fajar — balas komentar otomatis IG & Facebook (jadwal Cron Trigger, mis. tiap 5 menit):
 *   META_PAGE_TOKEN     (secret)  token halaman United Go (sama dengan di GitHub)
 *   META_PAGE_ID        (text)    ID Facebook Page
 *   META_IG_USER_ID     (text)    ID akun Instagram bisnis
 *   GEMINI_API_KEY      (secret)  kunci Google AI Studio (sama dengan di GitHub)
 *   AUTO_REPLY          (text)    "0" untuk mematikan sementara (kosong/1 = aktif)
 *   FAJAR_LAPOR         (text)    "0" = jangan kirim laporan balasan ke Telegram (bawaan: kirim)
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
💬 *Fajar* — balas komentar IG & FB otomatis tiap 5 menit · "Fajar, balas komentar" (cek sekarang) · "Fajar, status" · "Fajar, cek token" · "Fajar, ambil token halaman"
🎬 *Reza* — "Reza, buat reels" · "Reza, buat reels soal Mainoo" (draft dulu) · "Reza, posting" · "Reza, batal" · "Reza, langsung <topik>"

Jenis konten yang dikenali: kapten, differential, harga, fixture, polling, promo, berita.

⌨️ *Perintah cepat:* /jadwal /status /berita /posting /batal /langsung /reels /reels\\_posting /reels\\_batal /kapten /differential /harga /fixture /polling /promo /laporan /komentar /fajar /token /prompt /cta /menu /tutup`;

export default {
  // Cron Trigger (Cloudflare → Settings → Triggers → Cron: */5 * * * *): jadwal 6 konten/hari + Fajar membalas komentar
  async scheduled(event, env, ctx) {
    ctx.waitUntil(pinDailySchedule(env).catch(() => {}));
    ctx.waitUntil((async () => { if (await onceEvery("menu-perintah-v3", 24)) await registerMenu(env); })().catch(() => {}));
    ctx.waitUntil(runSchedule(env, event.scheduledTime).catch(async (e) => {
      if (env.OWNER_CHAT_ID && await onceEvery("jadwalerr:" + String(e.message || e).slice(0, 40), 3))
        await say(env, env.OWNER_CHAT_ID, "raka", `⚠️ Jadwal otomatis gagal memanggil GitHub: ${String(e.message || e).slice(0, 200)}`);
    }));
    ctx.waitUntil((async () => {
      const r = await fajarRun(env, {});
      if (!env.OWNER_CHAT_ID) return;
      if (r.replied.length && env.FAJAR_LAPOR !== "0") return say(env, env.OWNER_CHAT_ID, "fajar", fajarSummary(r));
      // error (mis. izin token kurang) cukup dilaporkan sekali tiap 6 jam, bukan tiap 5 menit
      if (r.errors.length && await onceEvery("err:" + r.errors[0].slice(0, 60), 6)) await say(env, env.OWNER_CHAT_ID, "fajar", fajarSummary(r));
    })());
  },
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    if (req.method === "GET" && url.pathname === "/setup") return setup(url, env);
    if (req.method === "GET" && url.pathname === "/live") return live(env);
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
    // Telegram mengirim ulang pesan yang dijawab lambat → abaikan update yang sudah pernah diterima
    if (upd.update_id && await memHas("upd:" + upd.update_id)) return ok();
    if (upd.update_id) await memSet("upd:" + upd.update_id, 2);
    // jawab Telegram SEGERA, pekerjaan (mis. Fajar membalas komentar) lanjut di belakang layar
    const job = (async () => {
      try { await handle(env, chat, msg); }
      catch (e) { await send(env, chat, `⚠️ Error: ${String(e.message || e).slice(0, 300)}`); }
    })();
    if (ctx && ctx.waitUntil) ctx.waitUntil(job); else await job;
    return ok();
  },
};

/* ---------------- MENU PERINTAH (tombol "/" di Telegram + tombol keyboard) ---------------- */
// [perintah, keterangan di menu, kalimat yang dijalankan]
export const COMMANDS = [
  ["menu", "Tampilkan tombol menu", "menu"],
  ["tutup", "Sembunyikan tombol menu", "tutup menu"],
  ["jadwal", "Jadwal konten hari ini", "Raka, jadwal"],
  ["status", "Status kerja terakhir", "Raka, status"],
  ["berita", "Draft berita MU terbaru", "Dimas, berita"],
  ["posting", "Tayangkan draft gambar terakhir", "Yoga, posting"],
  ["batal", "Buang draft gambar terakhir", "Yoga, batal"],
  ["langsung", "Buat & langsung tayang berita MU", "Yoga, langsung berita"],
  ["reels", "Buat video Reels (draft dulu)", "Reza, buat reels"],
  ["reels_posting", "Tayangkan draft Reels", "Reza, posting"],
  ["reels_batal", "Buang draft Reels", "Reza, batal"],
  ["kapten", "Draft rekomendasi kapten FPL", "Sari, kapten"],
  ["differential", "Draft differential FPL", "Sari, differential"],
  ["harga", "Draft price watch FPL", "Sari, harga"],
  ["fixture", "Draft preview laga", "Sari, fixture"],
  ["polling", "Draft polling debat", "Sari, polling"],
  ["promo", "Draft promo FPL Squad Hack", "Sari, promo"],
  ["laporan", "Laporan performa (Nadia)", "Nadia, laporan"],
  ["komentar", "Balas komentar IG & FB sekarang", "Fajar, balas komentar"],
  ["fajar", "Status balas komentar otomatis", "Fajar, status"],
  ["token", "Cek token Meta", "Fajar, cek token"],
  ["prompt", "Prompt gambar untuk ChatGPT", "Bima, prompt"],
  ["cta", "Info CTA & monetisasi", "Tari, cta"],
];
// tombol keyboard di bawah kolom ketik (label → kalimat)
const BUTTONS = [
  [["📅 Jadwal", "Raka, jadwal"], ["📊 Status", "Raka, status"], ["📰 Berita", "Dimas, berita"]],
  [["✅ Posting draft", "Yoga, posting"], ["🗑️ Batal draft", "Yoga, batal"], ["⚡ Langsung", "Yoga, langsung berita"]],
  [["🎬 Reels", "Reza, buat reels"], ["✅ Posting Reels", "Reza, posting"], ["🗑️ Batal Reels", "Reza, batal"]],
  [["⚽ Kapten FPL", "Sari, kapten"], ["💎 Differential", "Sari, differential"], ["💹 Harga", "Sari, harga"]],
  [["💬 Balas komentar", "Fajar, balas komentar"], ["🔑 Cek token", "Fajar, cek token"], ["📈 Laporan", "Nadia, laporan"]],
  [["🔽 Tutup menu", "tutup menu"]],
];
const BUTTON_MAP = Object.fromEntries(BUTTONS.flat());
// tidak permanen: bisa disembunyikan dengan tombol ⌨️ di Telegram, atau "🔽 Tutup menu" / ketik /tutup; muncul lagi dengan /menu
const KEYBOARD = { keyboard: BUTTONS.map((r) => r.map(([label]) => ({ text: label }))), resize_keyboard: true, is_persistent: false };

// "/reels_posting@UnitedGoBot topik" atau "📅 Jadwal" → kalimat perintah biasa
export function normalize(text) {
  const t = (text || "").trim();
  if (BUTTON_MAP[t]) return BUTTON_MAP[t];
  const m = t.match(/^\/([a-z_]+)(?:@\w+)?\s*(.*)$/is);
  if (!m) return t;
  const c = COMMANDS.find(([cmd]) => cmd === m[1].toLowerCase());
  if (!c) return t;
  return m[2] ? `${c[2]} ${m[2]}` : c[2];
}

async function registerMenu(env) {
  const commands = COMMANDS.map(([command, description]) => ({ command, description }));
  const r = await tg(env, "setMyCommands", { commands });
  await tg(env, "setChatMenuButton", { menu_button: { type: "commands" } });
  return r;
}

/* ---------------- logika perintah (bisa dites tanpa Telegram) ---------------- */
export function parse(text) {
  const t = normalize(text);
  const m = t.match(/^\/?(raka|dimas|sari|bima|tari|yoga|nadia|fajar|reza)\b[\s,:.!-]*(.*)$/is);
  const agent = m ? m[1].toLowerCase() : null;
  const rest = (m ? m[2] : t).trim();
  const low = rest.toLowerCase();
  const kind = (KINDS.find(([re]) => re.test(low)) || [])[1] || null;
  let topic = rest, prev;
  do { prev = topic; topic = topic.replace(/^(tolong|tulis|buat(kan)?|bikin(kan)?|berita|cari(kan)?|langsung|sekarang|posting|draft|prompt|soal|tentang|konten|dong|ya|video|reels?)\b[\s:,-]*/i, "").trim(); } while (topic !== prev);
  // kata jenis konten saja ("kapten", "harga FPL") bukan topik
  if (kind && /^(fpl\s*)?(kapten|captain|differential|diferensial|harga|price( watch)?|fixture|preview|polling|debat|voting|vote|promo|squad hack|tool|berita|news|kabar)(\s*fpl)?$/i.test(topic)) topic = "";
  if (/^(tutup|sembunyikan|hide)( menu)?$/i.test(t)) return { action: "hide_menu" };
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
      if (/(ambil|kirim|minta).*token|token halaman/.test(low)) return { agent, action: "fajar_pagetoken" };
      if (/token|diagnos|periksa/.test(low)) return { agent, action: "fajar_token" };
      if (/status|aktif|cek status/.test(low)) return { agent, action: "fajar_status" };
      return { agent, action: "fajar_run" };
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
  if (p.action === "hide_menu")
    return tg(env, "sendMessage", { chat_id: chat, text: "Menu disembunyikan 👍 Ketik /menu untuk menampilkannya lagi.", reply_markup: { remove_keyboard: true } });
  if (p.action === "help") {
    await registerMenu(env).catch(() => {});
    const r = await tg(env, "sendMessage", { chat_id: chat, text: HELP + "\n\n👇 Pakai tombol di bawah, atau ketuk tombol *Menu* / ketik */* untuk daftar perintah. Sembunyikan tombol: 🔽 Tutup menu atau /tutup — tampilkan lagi: /menu",
      parse_mode: "Markdown", reply_markup: KEYBOARD, disable_web_page_preview: true });
    if (!r.ok) await tg(env, "sendMessage", { chat_id: chat, text: HELP.replace(/[*_`]/g, ""), reply_markup: KEYBOARD });
    return;
  }
  if (p.action === "prompt")
    return say(env, chat, "bima", `Salin prompt ini ke ChatGPT Go, lalu kirim gambarnya ke sini:\n\n${chatgptPrompt(p.topic)}`);
  if (p.action === "cta")
    return say(env, chat, "tari", "CTA berputar otomatis: FPL Squad Hack → Grup Premium → Affiliate → Sponsor. Ubah teks & link bio di config.yaml bagian monetization.");
  if (p.action === "schedule") return say(env, chat, "raka", await scheduleText(env));
  if (p.action === "status") return say(env, chat, "raka", await status(env));
  if (p.action === "fajar_status") return say(env, chat, "fajar", fajarStatus(env));
  if (p.action === "fajar_token") return say(env, chat, "fajar", await tokenCheck(env));
  if (p.action === "fajar_pagetoken") {
    const pt = await pageToken(env);
    let ok = false;
    try { const me = await graph(env, "me", { fields: "id" }, "GET", pt.token); ok = String(me.id) === String(env.META_PAGE_ID); } catch (e) {}
    if (!ok) return say(env, chat, "fajar", "Belum bisa mengambil token halaman. Ketik \"Fajar, cek token\" untuk melihat penyebabnya.");
    await say(env, chat, "fajar", "Ini TOKEN HALAMAN United Go (tidak kedaluwarsa). KETUK tulisan token di pesan berikutnya → otomatis tersalin. Tempel ke META_PAGE_TOKEN di GitHub DAN Cloudflare, lalu HAPUS pesan token itu dari chat ini.");
    // format <code>: sekali ketuk langsung tersalin di Telegram (HP & desktop)
    const r = await tg(env, "sendMessage", { chat_id: chat, text: `<code>${pt.token}</code>`, parse_mode: "HTML" });
    if (!r.ok) await tg(env, "sendMessage", { chat_id: chat, text: pt.token });
    return;
  }
  if (p.action === "fajar_run") {
    const r = await fajarRun(env, { force: true });
    return say(env, chat, "fajar", fajarSummary(r) || "Sudah aku cek: belum ada komentar baru yang perlu dibalas 👍");
  }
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
async function dispatch(env, task, kind, topic, slot = "0") {
  const r = await fetch(`https://api.github.com/repos/${env.GH_REPO}/actions/workflows/office.yml/dispatches`, {
    method: "POST",
    headers: { Authorization: `Bearer ${env.GH_TOKEN}`, Accept: "application/vnd.github+json", "User-Agent": "united-go-bot" },
    body: JSON.stringify({ ref: "main", inputs: { task, kind, topic: topic.slice(0, 200), slot } }),
  });
  if (r.status !== 204) throw new Error(`GitHub menolak (${r.status}): ${(await r.text()).slice(0, 200)}`);
}

async function dispatchReels(env, tugas, topik, mode, ke = "0") {
  const r = await fetch(`https://api.github.com/repos/${env.GH_REPO}/actions/workflows/reels.yml/dispatches`, {
    method: "POST",
    headers: { Authorization: `Bearer ${env.GH_TOKEN}`, Accept: "application/vnd.github+json", "User-Agent": "united-go-bot" },
    body: JSON.stringify({ ref: "main", inputs: { tugas, topik: topik.slice(0, 200), mode, ke } }),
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
  const m = await registerMenu(env).catch((e) => ({ ok: false, description: String(e) }));
  return new Response(r.ok ? `Webhook terpasang ✅ Menu perintah ${m.ok ? "terpasang ✅" : "gagal: " + (m.description || "")}. Sekarang chat bot-mu di Telegram dan ketik /menu.` : `Gagal: ${JSON.stringify(r)}`,
    { headers: { "content-type": "text/plain; charset=utf-8" } });
}

async function tg(env, method, body) {
  const r = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${method}`,
    { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  return r.json();
}
const esc = (t) => String(t).replace(/([_*`\[])/g, "\\$1");
const say = (env, chat, agent, text) => send(env, chat, `${AGENTS[agent].emoji} *${agent[0].toUpperCase() + agent.slice(1)}*: ${esc(text)}`);
async function send(env, chat, text) {
  const r = await tg(env, "sendMessage", { chat_id: chat, text, parse_mode: "Markdown", disable_web_page_preview: true });
  if (!r.ok) await tg(env, "sendMessage", { chat_id: chat, text: text.replace(/\\([_*`\[])/g, "$1").replace(/[*`]/g, "") }); // cadangan bila Markdown gagal
}
const ok = () => new Response("ok");

/* ---------------- JADWAL KONTEN 6x SEHARI (Telegram + Markas 3D) ---------------- */
// Worker inilah yang MENJALANKAN jadwal (cron GitHub sering telat berjam-jam).
// Cloudflare → Settings → Triggers → Cron: */5 * * * *  (sudah dipasang untuk Fajar).
// Jam dipilih mengikuti jam ramai Instagram Indonesia (pagi berangkat, istirahat siang, pulang kerja, prime time malam).
const JADWAL = [
  { t: "06:30", type: "gambar", slot: 0 },
  { t: "12:00", type: "gambar", slot: 1 },
  { t: "15:30", type: "gambar", slot: 2 },
  { t: "17:30", type: "video", ke: 0 },
  { t: "19:00", type: "gambar", slot: 3 },
  { t: "20:30", type: "fpl", slot: 4 },
];
// Sama dengan config.yaml → calendar (0 = Senin): [06:30, 12:00, 15:30, 19:00, 20:30-FPL]
const CALENDAR = {
  0: ["mu_news", "mu_news", "engagement_poll", "mu_news", "price_watch"],
  1: ["mu_news", "mu_news", "mu_news", "mu_news", "fpl_differential"],
  2: ["mu_news", "mu_news", "fixture_preview", "mu_news", "price_watch"],
  3: ["mu_news", "mu_news", "engagement_poll", "mu_news", "fpl_differential"],
  4: ["mu_news", "mu_news", "promo_tool", "mu_news", "fpl_captain"],
  5: ["mu_news", "mu_news", "fixture_preview", "mu_news", "fpl_captain"],
  6: ["mu_news", "mu_news", "engagement_poll", "mu_news", "price_watch"],
};
const VIDEO_ID = { 0: "Reels Harian (format otomatis)", 1: "Reels Berita Terbaru", 2: "Reels Laga & Data", 3: "Reels Transfer & Opini" };
const KIND_ID = { mu_news: "Berita MU", fpl_captain: "Kapten FPL", fpl_differential: "Differential FPL", price_watch: "Price Watch FPL",
  fixture_preview: "Preview Laga", engagement_poll: "Polling Debat", promo_tool: "Promo FPL Squad Hack" };
const HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"];

function wibNow(ms) { const d = new Date((ms || Date.now()) + 7 * 3600e3); return { d, wd: (d.getUTCDay() + 6) % 7, hm: d.getUTCHours() * 60 + d.getUTCMinutes(), date: d.toISOString().slice(0, 10) }; }
const toMin = (t) => +t.slice(0, 2) * 60 + +t.slice(3, 5);

function dayItems(wd) {
  const items = JADWAL.map((j) => {
    if (j.type === "video") return { t: j.t, who: "Reza", label: `🎬 ${VIDEO_ID[j.ke]}`, kind: "reels", task: "reels", ke: j.ke };
    const k = (CALENDAR[wd] || [])[j.slot];
    return { t: j.t, who: k === "mu_news" ? "Dimas · Sari · Bima · Yoga" : "Sari · Bima · Yoga",
      label: `${j.type === "fpl" ? "⚽" : "🖼️"} ${KIND_ID[k] || k}`, kind: k, task: "post", slot: j.slot };
  });
  if (wd === 0) items.push({ t: "10:15", who: "Nadia", label: "📊 Laporan mingguan", kind: "report", task: "analyze" });
  return items.sort((a, b) => toMin(a.t) - toMin(b.t));
}

// Dipanggil cron tiap 5 menit: jalankan slot yang jamnya jatuh di jendela 5 menit ini (sekali per hari per slot).
async function runSchedule(env, when) {
  if (!env.GH_TOKEN || !env.GH_REPO || env.JADWAL_AKTIF === "0") return;
  const n = wibNow(when);
  for (const it of dayItems(n.wd)) {
    const m = toMin(it.t);
    if (n.hm < m || n.hm >= m + 5) continue;
    if (!(await onceEvery(`jadwal:${n.date}:${it.t}`, 20))) continue;
    if (it.task === "reels") await dispatchReels(env, "buat", "", "", String(it.ke));
    else if (it.task === "analyze") await dispatch(env, "analyze", "", "");
    else await dispatch(env, "post", it.kind, "", String(it.slot));
  }
}

async function runsToday(env) {
  if (!env.MARKAS_URL) return [];
  const out = [];
  for (const f of ["status.json", "reels.json"]) {
    try { const r = await fetch(`${env.MARKAS_URL}/${f}?t=${Date.now()}`); if (r.ok) out.push(...((await r.json()).runs || [])); } catch (e) {}
  }
  const today = wibNow().date;
  return out.filter((r) => String(r.started || "").slice(0, 10) === today);
}

async function scheduleText(env, withWeek = true) {
  const n = wibNow(), runs = await runsToday(env);
  const lines = [`🗓️ Jadwal konten ${HARI[n.wd]}, ${n.date} (WIB) — ${JADWAL.length} konten`];
  const used = new Set();
  let nextMarked = false;
  for (const it of dayItems(n.wd)) {
    const m = toMin(it.t);
    const done = runs.find((r, i) => !used.has(i) && !r.error && (it.task === "reels" ? r.task === "reels" : r.task !== "reels")
      && (+String(r.started).slice(11, 13) * 60 + +String(r.started).slice(14, 16)) >= m - 5
      && (+String(r.started).slice(11, 13) * 60 + +String(r.started).slice(14, 16)) <= m + 75 && (used.add(runs.indexOf(r)) || true));
    let icon = "⏳";
    if (done) icon = "✅";
    else if (m < n.hm - 40) icon = "⚠️";
    else if (!nextMarked) { icon = "▶️"; nextMarked = true; }
    lines.push(`${icon} ${it.t} · ${it.label} — ${it.who}`);
  }
  lines.push("💬 Tiap 5 menit · Fajar membalas komentar IG & FB");
  if (withWeek) {
    lines.push("", "Minggu ini — 15:30 & 20:30 (FPL):");
    for (let d = 0; d < 7; d++) lines.push(`${d === n.wd ? "👉" : "•"} ${HARI[d]}: ${KIND_ID[CALENDAR[d][2]]} · ${KIND_ID[CALENDAR[d][4]]}`);
    lines.push("(06:30, 12:00, 19:00: Berita MU · 17:30: Reels)");
  }
  lines.push("", "Lihat kantornya live: " + (env.MARKAS_URL || "-"));
  return lines.join("\n");
}

async function pinDailySchedule(env) {
  const n = wibNow();
  if (!env.OWNER_CHAT_ID || n.hm < 6 * 60 || n.hm > 6 * 60 + 9) return;          // tiap pagi 06:00–06:09 WIB
  if (!(await onceEvery("pin:" + n.date, 20))) return;
  const j = await tg(env, "sendMessage", { chat_id: env.OWNER_CHAT_ID, text: await scheduleText(env), disable_notification: true });
  if (j.ok) await tg(env, "pinChatMessage", { chat_id: env.OWNER_CHAT_ID, message_id: j.result.message_id, disable_notification: true });
}

// Markas 3D bertanya: "ada pekerjaan yang sedang berjalan?" → karyawan langsung kembali ke meja
async function live(env) {
  const cache = caches.default, key = new Request("https://live.cache/state");
  let hit = await cache.match(key);
  if (!hit) {
    const state = { busy: false, jobs: [], at: new Date().toISOString() };
    try {
      for (const st of ["in_progress", "queued"]) {
        const r = await fetch(`https://api.github.com/repos/${env.GH_REPO}/actions/runs?status=${st}&per_page=5`, {
          headers: { Authorization: `Bearer ${env.GH_TOKEN}`, Accept: "application/vnd.github+json", "User-Agent": "united-go-bot" } });
        if (!r.ok) continue;
        for (const w of (await r.json()).workflow_runs || []) {
          const min = new Date(w.created_at).getUTCMinutes(), hr = new Date(w.created_at).getUTCHours();
          let team = "office";
          if (/reels/i.test(w.name)) team = "reels";
          else if (w.event === "schedule" && min >= 25) team = "reply";
          else if (w.event === "schedule" && hr === 2 && new Date(w.created_at).getUTCDay() === 1) team = "analyze";
          state.jobs.push({ team, event: w.event, status: w.status, started: w.created_at });
        }
      }
      state.busy = state.jobs.length > 0;
    } catch (e) { state.error = String(e.message || e); }
    hit = new Response(JSON.stringify(state), { headers: { "content-type": "application/json", "Cache-Control": "max-age=15" } });
    try { await cache.put(key, hit.clone()); } catch (e) {}
  }
  const res = new Response(hit.body, hit);
  res.headers.set("Access-Control-Allow-Origin", "*");
  return res;
}

/* ---------------- FAJAR: balas komentar Instagram & Facebook otomatis ---------------- */
const GV = "v23.0";
const MAX_REPLY_PER_RUN = 6;          // batas per putaran (5 menit) supaya tidak terlihat spam & hemat kuota
const MAX_AGE_H = 72;                 // hanya komentar ≤ 3 hari terakhir
const FAJAR_SYS = `Kamu Fajar, admin komunitas akun fans Manchester United "United Go" (@unitedgo.id) yang membahas kabar MU dan tips FPL.
Tugas: menulis SATU balasan komentar.
Aturan:
- Ramah, santai, gaya anak bola Indonesia; kalau komentar berbahasa Inggris, balas dalam bahasa Inggris.
- Maksimal 25 kata, boleh 1-2 emoji. Tanpa tanda kutip, tanpa tagar.
- Jangan mengarang fakta, skor, rumor, atau janji. Kalau ditanya hal yang kamu tidak tahu pasti, ajak follow untuk update.
- Pertanyaan soal link, promo, grup premium, atau tool FPL → arahkan ke link di bio.
- Kritik yang sopan → terima kasih & tanggapi dengan dewasa. Pendapat/debat → tanggapi seru, tetap netral & sopan.
- Balas persis SKIP (tanpa kata lain) bila komentar: spam, promosi akun/jualan lain, link mencurigakan, penipuan, kasar/menghina,
  SARA, politik, seksual, atau sensitif.`;

function metaReady(env) { return !!(env.META_PAGE_TOKEN && (env.META_IG_USER_ID || env.META_PAGE_ID) && env.GEMINI_API_KEY); }

// Bersihkan token yang tersalin berantakan: spasi, enter, tanda kutip, karakter tak terlihat,
// atau teks lain yang ikut tertempel (mis. "access_token=EAA...", "Bearer EAA..."). Token Meta selalu diawali "EAA".
const cleanTok = (t) => {
  const s = String(t || "").replace(/[\u200B-\u200D\uFEFF\u00A0]/g, "").replace(/\s+/g, "");
  const m = s.match(/EAA[A-Za-z0-9]{20,}/);
  return m ? m[0] : s.replace(/^["']+|["',]+$/g, "");
};

async function graph(env, path, params = {}, method = "GET", token = null) {
  const url = new URL(`https://graph.facebook.com/${GV}/${path}`);
  const body = new URLSearchParams({ ...params, access_token: token || cleanTok(env.META_PAGE_TOKEN) });
  const r = method === "GET" ? await fetch(`${url}?${body}`) : await fetch(url, { method, body });
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.error) {
    const er = j.error || {};
    throw new Error(`${path.split("/")[0]}: ${er.message || r.status}${er.code ? ` [kode ${er.code}${er.error_subcode ? "/" + er.error_subcode : ""}]` : ""}`);
  }
  return j;
}

// Kalau yang terpasang token AKUN / System User, tukar otomatis ke token HALAMAN untuk urusan Facebook
async function pageToken(env) {
  try {
    const j = await graph(env, env.META_PAGE_ID, { fields: "access_token" });
    if (j.access_token) return { token: j.access_token, swapped: true };
  } catch (e) { /* sudah token halaman, atau tidak punya akses */ }
  return { token: cleanTok(env.META_PAGE_TOKEN), swapped: false };
}

// ingatan kecil (Cache API, gratis) supaya komentar yang di-SKIP tidak dinilai ulang tiap 5 menit
const memKey = (k) => new Request(`https://fajar.cache/${encodeURIComponent(k)}`);
async function memHas(k) { try { return !!(await caches.default.match(memKey(k))); } catch (e) { return false; } }
async function memSet(k, hours = 168) {
  try { await caches.default.put(memKey(k), new Response("1", { headers: { "Cache-Control": `max-age=${hours * 3600}` } })); } catch (e) {}
}

async function gemini(env, prompt) {
  for (const model of ["gemini-flash-latest", "gemini-flash-lite-latest"]) {
    for (const thinking of [true, false]) {
      const gen = { temperature: 0.8, maxOutputTokens: 300, ...(thinking ? { thinkingConfig: { thinkingBudget: 0 } } : {}) };
      // kunci dikirim lewat header x-goog-api-key: cocok untuk format lama (AIza…) maupun baru (AQ.…)
      const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`, {
        method: "POST", headers: { "content-type": "application/json", "x-goog-api-key": String(env.GEMINI_API_KEY).trim() },
        body: JSON.stringify({ systemInstruction: { parts: [{ text: FAJAR_SYS }] }, contents: [{ parts: [{ text: prompt }] }], generationConfig: gen }),
      });
      if (r.status === 400 && thinking) continue;          // model tidak mendukung thinkingConfig → coba tanpa
      if (!r.ok) break;                                    // kuota/server sibuk → model berikutnya
      const j = await r.json();
      const text = ((((j.candidates || [])[0] || {}).content || {}).parts || []).map((p) => p.text || "").join("").trim();
      if (text) return text.replace(/^["'“]+|["'”]+$/g, "").trim();
      break;
    }
  }
  return null;
}

async function collect(env) {
  const out = [], errors = [], since = Date.now() - MAX_AGE_H * 3600e3;
  // Instagram
  if (env.META_IG_USER_ID) {
    try {
      const me = await graph(env, env.META_IG_USER_ID, { fields: "username" });
      const media = await graph(env, `${env.META_IG_USER_ID}/media`, { fields: "id,caption,comments_count,timestamp", limit: "10" });
      const withComments = (media.data || []).filter((m) => m.comments_count > 0).slice(0, 5);
      for (const m of withComments) {
        const cs = await graph(env, `${m.id}/comments`, { fields: "id,text,username,timestamp,replies{username}", limit: "50" });
        for (const c of cs.data || []) {
          if (!c.text || c.username === me.username || Date.parse(c.timestamp) < since) continue;
          if (((c.replies || {}).data || []).some((x) => x.username === me.username)) continue;
          out.push({ platform: "IG", id: c.id, user: c.username, text: c.text, post: m.caption || "", time: c.timestamp });
        }
      }
    } catch (e) { errors.push(`Instagram — ${e.message}`); }
  }
  // Facebook Page
  let fbToken = null;
  if (env.META_PAGE_ID) {
    try {
      fbToken = (await pageToken(env)).token;
      let posts;
      try {
        posts = await graph(env, `${env.META_PAGE_ID}/posts`, {
          fields: "id,message,comments.order(reverse_chronological).limit(30){id,message,from,created_time,comments.limit(10){from}}", limit: "8" }, "GET", fbToken);
      } catch (e1) {  // cadangan: ambil postingan dulu, lalu komentar per postingan
        const plain = await graph(env, `${env.META_PAGE_ID}/feed`, { fields: "id,message", limit: "6" }, "GET", fbToken);
        posts = { data: [] };
        for (const p of plain.data || []) {
          const cs = await graph(env, `${p.id}/comments`, { fields: "id,message,from,created_time,comments.limit(10){from}", order: "reverse_chronological", limit: "30" }, "GET", fbToken);
          posts.data.push({ ...p, comments: cs });
        }
      }
      for (const p of posts.data || []) {
        for (const c of ((p.comments || {}).data || [])) {
          if (!c.message || Date.parse(c.created_time) < since) continue;
          if (c.from && String(c.from.id) === String(env.META_PAGE_ID)) continue;
          if (((c.comments || {}).data || []).some((x) => x.from && String(x.from.id) === String(env.META_PAGE_ID))) continue;
          out.push({ platform: "FB", id: c.id, user: (c.from && c.from.name) || "teman", text: c.message, post: p.message || "", time: c.created_time });
        }
      }
    } catch (e) { errors.push(`Facebook — ${e.message}`); }
  }
  out.sort((a, b) => Date.parse(a.time) - Date.parse(b.time));  // yang paling lama menunggu dibalas duluan
  return { items: out, errors, fbToken };
}

async function fajarRun(env, { force = false } = {}) {
  const res = { replied: [], skipped: 0, errors: [], off: false };
  if (await memHas("fajar:lock")) return res;            // putaran lain sedang berjalan
  await memSet("fajar:lock", 0.05);                      // kunci ±3 menit
  try { return await fajarWork(env, force, res); } finally { try { await caches.default.delete(memKey("fajar:lock")); } catch (e) {} }
}

async function fajarWork(env, force, res) {
  if (env.AUTO_REPLY === "0" && !force) { res.off = true; return res; }
  if (!metaReady(env)) { res.errors.push("Variabel META_PAGE_TOKEN / META_PAGE_ID / META_IG_USER_ID / GEMINI_API_KEY belum diisi di Cloudflare."); return res; }
  const { items, errors, fbToken } = await collect(env);
  res.errors.push(...errors);
  for (const c of items) {
    if (res.replied.length >= MAX_REPLY_PER_RUN) break;
    if (await memHas(c.id)) continue;
    const reply = await gemini(env, `Platform: ${c.platform === "IG" ? "Instagram" : "Facebook"}\nCaption postingan: ${c.post.slice(0, 400)}\n` +
                                    `Komentar dari ${c.user}: ${c.text.slice(0, 500)}\n\nTulis balasannya.`);
    if (!reply) { res.errors.push("Gemini sedang tidak tersedia, dicoba lagi putaran berikutnya."); break; }
    if (/^SKIP\b/i.test(reply)) { res.skipped++; await memSet(c.id); continue; }
    try {
      if (c.platform === "IG") await graph(env, `${c.id}/replies`, { message: reply.slice(0, 300) }, "POST");
      else await graph(env, `${c.id}/comments`, { message: reply.slice(0, 300) }, "POST", fbToken);
      await memSet(c.id);
      res.replied.push({ ...c, reply });
    } catch (e) { res.errors.push(`${c.platform} balas — ${e.message}`); await memSet(c.id, 6); }
  }
  return res;
}

async function onceEvery(key, hours) { if (await memHas(key)) return false; await memSet(key, hours); return true; }

function fajarSummary(r) {
  const lines = [];
  if (r.replied.length) {
    lines.push(`Membalas ${r.replied.length} komentar:`);
    r.replied.forEach((x) => lines.push(`• ${x.platform} ${x.platform === "IG" ? "@" : ""}${x.user}: "${x.text.slice(0, 60)}"\n   ↳ ${x.reply}`));
  }
  if (r.skipped) lines.push(`(${r.skipped} komentar spam/sensitif dilewati)`);
  if (r.errors.length) lines.push("⚠️ " + r.errors.join("\n⚠️ ").slice(0, 700));
  return lines.join("\n");
}

async function tokenCheck(env) {
  const L = [], raw = String(env.META_PAGE_TOKEN || "");
  if (!raw) return "META_PAGE_TOKEN belum diisi di Cloudflare.";
  const ct = cleanTok(raw);
  L.push(`Token: ${ct.slice(0, 6)}… (${ct.length} karakter)` + (raw !== ct ? " — ada spasi/tanda kutip/teks lain ikut tersalin (sudah aku bersihkan otomatis)" : ""));
  if (!ct.startsWith("EAA")) L.push("❌ Isi META_PAGE_TOKEN di Cloudflare BUKAN token Meta (token asli selalu diawali EAA). Tempel ulang tokennya.");
  else if (ct.length < 100) L.push("⚠️ Token terlalu pendek — kemungkinan terpotong saat disalin. Tempel ulang tokennya utuh.");
  try {
    const me = await graph(env, "me", { fields: "id,name" });
    L.push(String(me.id) === String(env.META_PAGE_ID) ? `✅ Jenis: token HALAMAN (${me.name})` : `ℹ️ Jenis: token AKUN / System User (${me.name}) — bukan token halaman`);
  } catch (e) { L.push(`❌ Token ditolak Meta: ${e.message}`); return L.join("\n"); }
  try { const ig = await graph(env, env.META_IG_USER_ID, { fields: "username" }); L.push(`✅ Instagram @${ig.username}: bisa diakses`); }
  catch (e) { L.push(`❌ Instagram: ${e.message}`); }
  const pt = await pageToken(env);
  if (pt.swapped) L.push("🔄 Token halaman berhasil diambil otomatis dari token akun (Facebook memakai token itu).");
  try { await graph(env, `${env.META_PAGE_ID}/feed`, { fields: "id", limit: "1" }, "GET", pt.token); L.push("✅ Facebook Page: postingan bisa dibaca"); }
  catch (e) { L.push(`❌ Facebook Page: ${e.message}`); }
  return L.join("\n");
}

function fajarStatus(env) {
  const parts = [
    env.AUTO_REPLY === "0" ? "Balas otomatis: MATI (AUTO_REPLY=0)" : "Balas otomatis: AKTIF · Instagram & Facebook",
    `Instagram: ${env.META_IG_USER_ID ? "tersambung" : "META_IG_USER_ID belum diisi"} · Facebook: ${env.META_PAGE_ID ? "tersambung" : "META_PAGE_ID belum diisi"}`,
    `AI: ${env.GEMINI_API_KEY ? "Gemini siap" : "GEMINI_API_KEY belum diisi"} · token Meta: ${env.META_PAGE_TOKEN ? "ada" : "belum diisi"}`,
    `Maks ${MAX_REPLY_PER_RUN} balasan per 5 menit, komentar ≤ ${MAX_AGE_H} jam. Laporan ke Telegram: ${env.FAJAR_LAPOR === "0" ? "mati" : "aktif"}.`,
  ];
  return parts.join("\n");
}
