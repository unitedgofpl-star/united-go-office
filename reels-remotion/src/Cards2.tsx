import React from "react";
import { Easing, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { Gaya } from "./themes";
import { Card } from "./types";

const ease = { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.16, 1, 0.3, 1) } as const;
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

// Kartu profil pemain + statistik musim ini (data FPL resmi)
export const PlayerCard: React.FC<{ card: Extract<Card, { type: "pemain" }>; g: Gaya }> = ({ card, g }) => {
  const frame = useCurrentFrame();
  return (
    <div
      style={{
        position: "absolute",
        left: 50,
        right: 50,
        top: 300,
        background: "rgba(8,8,12,0.86)",
        border: `3px solid ${g.p}`,
        borderRadius: 26,
        padding: "26px 30px 30px",
        boxShadow: "0 24px 60px rgba(0,0,0,.55)",
        translate: `0px ${interpolate(frame, [0, 10], [80, 0], ease)}px`,
        opacity: interpolate(frame, [0, 6], [0, 1], clamp),
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 22 }}>
        {card.photo ? (
          <Img src={staticFile(card.photo)} style={{ width: 150, height: 150, objectFit: "cover", objectPosition: "50% 20%", borderRadius: 999, border: `5px solid ${g.p}` }} />
        ) : card.team.crest ? (
          <Img src={staticFile(card.team.crest)} style={{ width: 130, height: 130, objectFit: "contain" }} />
        ) : null}
        <div>
          <div style={{ fontFamily: "Inter", fontWeight: 900, fontSize: 28, color: g.p, letterSpacing: 3 }}>{card.pos} · {card.team.short}</div>
          <div style={{ fontFamily: "Anton", fontSize: 78, lineHeight: 1, color: "#fff", textTransform: "uppercase" }}>{card.name}</div>
        </div>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: `repeat(${Math.min(4, card.stats.length)}, 1fr)`, gap: 14, marginTop: 26 }}>
        {card.stats.map((s, i) => (
          <div
            key={i}
            style={{
              background: "rgba(255,255,255,.07)",
              borderRadius: 16,
              padding: "14px 6px 12px",
              textAlign: "center",
              scale: interpolate(frame, [6 + i * 3, 14 + i * 3], [0.4, 1], { ...ease, output: "perceptual-scale" }),
            }}
          >
            <div style={{ fontFamily: "Anton", fontSize: 64, lineHeight: 1, color: g.a === "#FFFFFF" ? g.p : g.a }}>{s.value}</div>
            <div style={{ fontFamily: "Inter", fontWeight: 800, fontSize: 22, color: "#cfcfcf", marginTop: 6, textTransform: "uppercase" }}>{s.label}</div>
          </div>
        ))}
      </div>
    </div>
  );
};

// Kutipan (hanya kalimat yang benar-benar ada di artikel)
export const QuoteCard: React.FC<{ card: Extract<Card, { type: "kutipan" }>; g: Gaya }> = ({ card, g }) => {
  const frame = useCurrentFrame();
  const chars = Math.round(interpolate(frame, [4, 4 + card.text.length * 0.9], [0, card.text.length], clamp));
  return (
    <div style={{ position: "absolute", left: 60, right: 60, top: 330, opacity: interpolate(frame, [0, 5], [0, 1], clamp) }}>
      <div style={{ fontFamily: "Anton", fontSize: 220, lineHeight: 0.6, color: g.p, height: 110 }}>“</div>
      <div
        style={{
          fontFamily: "Inter",
          fontWeight: 900,
          fontSize: card.text.length > 90 ? 50 : 60,
          lineHeight: 1.18,
          color: "#fff",
          background: "rgba(0,0,0,.62)",
          padding: "22px 28px",
          borderLeft: `10px solid ${g.p}`,
          borderRadius: 10,
        }}
      >
        {card.text.slice(0, chars)}
        <span style={{ opacity: chars < card.text.length ? 1 : 0, color: g.p }}>▍</span>
      </div>
      <div style={{ marginTop: 16, fontFamily: "Inter", fontWeight: 800, fontSize: 34, color: g.a === "#FFFFFF" ? g.p : g.a, textAlign: "right" }}>— {card.who}</div>
    </div>
  );
};

const STEPS = ["RUMOR", "NEGOSIASI", "SEPAKAT", "RESMI"];

// Status transfer: meteran Rumor → Negosiasi → Sepakat → Resmi
export const TransferCard: React.FC<{ card: Extract<Card, { type: "transfer" }>; g: Gaya }> = ({ card, g }) => {
  const frame = useCurrentFrame();
  const fill = interpolate(frame, [6, 26], [0, (card.status + 0.5) / STEPS.length], ease);
  return (
    <div
      style={{
        position: "absolute",
        left: 50,
        right: 50,
        top: 320,
        background: "rgba(10,10,10,.88)",
        border: `2px solid ${g.p}`,
        borderRadius: 22,
        padding: "26px 30px",
        translate: `${interpolate(frame, [0, 10], [-700, 0], ease)}px 0px`,
      }}
    >
      <div style={{ fontFamily: "Inter", fontWeight: 900, fontSize: 26, color: g.p, letterSpacing: 4 }}>STATUS TRANSFER</div>
      <div style={{ fontFamily: "Anton", fontSize: 74, color: "#fff", lineHeight: 1.05, textTransform: "uppercase", marginTop: 4 }}>{card.name}</div>
      {card.from || card.to ? (
        <div style={{ fontFamily: "Inter", fontWeight: 800, fontSize: 34, color: "#ddd", marginTop: 6 }}>
          {card.from || "?"} <span style={{ color: g.p }}>➜</span> {card.to || "?"}
        </div>
      ) : null}
      <div style={{ position: "relative", height: 18, background: "rgba(255,255,255,.15)", borderRadius: 99, marginTop: 28 }}>
        <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: `${fill * 100}%`, background: g.p, borderRadius: 99, boxShadow: `0 0 24px ${g.p}` }} />
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", marginTop: 14 }}>
        {STEPS.map((s, i) => (
          <div key={s} style={{ fontFamily: "Inter", fontWeight: 900, fontSize: 24, color: i <= card.status ? "#fff" : "rgba(255,255,255,.35)" }}>
            {i === card.status ? "● " : ""}
            {s}
          </div>
        ))}
      </div>
    </div>
  );
};

// Angka besar (mis. "£60 JUTA", "5 LAGA TANPA MENANG")
export const NumberCard: React.FC<{ card: Extract<Card, { type: "angka" }>; g: Gaya }> = ({ card, g }) => {
  const frame = useCurrentFrame();
  return (
    <div style={{ position: "absolute", left: 40, right: 40, top: 360, textAlign: "center" }}>
      <div
        style={{
          fontFamily: "Anton",
          fontSize: card.value.length > 7 ? 170 : 230,
          lineHeight: 1,
          color: g.a === "#FFFFFF" ? g.p : g.a,
          WebkitTextStroke: "12px #000",
          paintOrder: "stroke fill",
          scale: interpolate(frame, [0, 8], [2.2, 1], { ...ease, output: "perceptual-scale" }),
          opacity: interpolate(frame, [0, 3], [0, 1], clamp),
        }}
      >
        {card.value}
      </div>
      <div
        style={{
          display: "inline-block",
          marginTop: 10,
          background: g.p,
          color: g.id === "transfer" ? "#111" : "#fff",
          fontFamily: "Inter",
          fontWeight: 900,
          fontSize: 40,
          padding: "8px 22px",
          textTransform: "uppercase",
          opacity: interpolate(frame, [6, 11], [0, 1], clamp),
        }}
      >
        {card.label}
      </div>
    </div>
  );
};

// Polling di akhir video gaya debat
export const PollEnd: React.FC<{ a: string; b: string; g: Gaya }> = ({ a, b, g }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const row = (txt: string, key: string, d: number, col: string) => (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: 20,
        background: "rgba(255,255,255,.95)",
        borderRadius: 20,
        padding: "18px 24px",
        marginBottom: 18,
        boxShadow: "0 10px 0 rgba(0,0,0,.35)",
        translate: `${interpolate(frame, [d, d + 9], [800, 0], ease)}px 0px`,
      }}
    >
      <div style={{ width: 70, height: 70, borderRadius: 16, background: col, color: "#fff", fontFamily: "Anton", fontSize: 50, display: "grid", placeItems: "center" }}>{key}</div>
      <div style={{ fontFamily: "Inter", fontWeight: 900, fontSize: 42, color: "#111", textTransform: "uppercase", lineHeight: 1.1 }}>{txt}</div>
    </div>
  );
  return (
    <div style={{ position: "absolute", left: 60, right: 60, top: 820 }}>
      {row(a, "A", 6, g.p)}
      {row(b, "B", 12, "#DA291C")}
      <div style={{ textAlign: "center", fontFamily: "Inter", fontWeight: 900, fontSize: 40, color: g.a, marginTop: 10, scale: 1 + 0.04 * Math.sin((frame / fps) * Math.PI * 3) }}>
        KETIK A ATAU B DI KOMENTAR 👇
      </div>
    </div>
  );
};
