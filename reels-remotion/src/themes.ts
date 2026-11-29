// 5 GAYA VIDEO — dipilih otomatis sesuai isi berita, supaya tiap video tidak terlihat sama.
export type GayaId = "berita" | "breaking" | "laga" | "transfer" | "debat";

export type Gaya = {
  id: GayaId;
  label: string; // label kecil di pembuka
  p: string; // warna utama
  a: string; // warna aksen
  ink: string; // warna gelap latar
  shotSec: number; // panjang tiap potongan gambar
  cut: "flash" | "wipe" | "zoom" | "glitch" | "slide";
  sub: "outline" | "box" | "bar" | "karaoke" | "card"; // gaya subtitle
  hook: "banner" | "alert" | "scoreline" | "dossier" | "versus";
  ticker?: string; // teks berjalan di bawah (opsional)
  grade: string; // filter warna foto
};

export const GAYA: Record<GayaId, Gaya> = {
  berita: {
    id: "berita", label: "BERITA MU", p: "#DA291C", a: "#FFE500", ink: "#0B0B0F",
    shotSec: 2.1, cut: "flash", sub: "outline", hook: "banner", grade: "contrast(1.08) saturate(1.12)",
  },
  breaking: {
    id: "breaking", label: "BREAKING NEWS", p: "#E10600", a: "#FFFFFF", ink: "#120000",
    shotSec: 1.6, cut: "glitch", sub: "box", hook: "alert", ticker: "BREAKING NEWS • MANCHESTER UNITED • UPDATE TERBARU •",
    grade: "contrast(1.15) saturate(1.05)",
  },
  laga: {
    id: "laga", label: "MATCH REPORT", p: "#0FA958", a: "#FFFFFF", ink: "#04140B",
    shotSec: 2.4, cut: "wipe", sub: "bar", hook: "scoreline", grade: "contrast(1.1) saturate(1.2)",
  },
  transfer: {
    id: "transfer", label: "TRANSFER UPDATE", p: "#D4AF37", a: "#FFFFFF", ink: "#0A0A0A",
    shotSec: 2.8, cut: "zoom", sub: "card", hook: "dossier", ticker: "BURSA TRANSFER • RUMOR • NEGOSIASI • RESMI •",
    grade: "contrast(1.06) saturate(0.85) sepia(0.12)",
  },
  debat: {
    id: "debat", label: "DEBAT REDS", p: "#2F6BFF", a: "#FFD400", ink: "#060B1E",
    shotSec: 2.6, cut: "slide", sub: "karaoke", hook: "versus", grade: "contrast(1.05) saturate(1.1) hue-rotate(-4deg)",
  },
};

export const gayaOf = (id?: string | null): Gaya => GAYA[(id as GayaId) || "berita"] ?? GAYA.berita;
