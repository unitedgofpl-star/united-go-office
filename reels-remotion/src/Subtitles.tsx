import { createTikTokStyleCaptions } from "@remotion/captions";
import type { Caption, TikTokPage } from "@remotion/captions";
import React, { useMemo } from "react";
import { AbsoluteFill, Sequence, useCurrentFrame, useVideoConfig } from "remotion";
import { Gaya, GAYA } from "./themes";
import { Scene } from "./types";

const COMBINE_MS = 1700; // ±5-8 kata per baris, gaya subtitle berita

// Subtitle kecil & rapi di tengah-bawah (seperti kanal berita bola), kata yang diucapkan menyala kuning.
export const Subtitles: React.FC<{ captions: Caption[]; scenes: Scene[]; g?: Gaya }> = ({ captions, scenes, g = GAYA.berita }) => {
  const { fps } = useVideoConfig();
  const { pages } = useMemo(() => createTikTokStyleCaptions({ captions, combineTokensWithinMilliseconds: COMBINE_MS }), [captions]);
  return (
    <AbsoluteFill>
      {pages.map((page, i) => {
        const next = pages[i + 1] ?? null;
        const from = Math.round((page.startMs / 1000) * fps);
        const to = Math.round(Math.min(next ? (next.startMs / 1000) * fps : Infinity, ((page.startMs + COMBINE_MS * 2) / 1000) * fps));
        if (to - from <= 0) return null;
        return (
          <Sequence key={i} from={from} durationInFrames={to - from} layout="none">
            <Line page={page} scenes={scenes} g={g} />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};

const Line: React.FC<{ page: TikTokPage; scenes: Scene[]; g: Gaya }> = ({ page, scenes, g }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const now = page.startMs + (frame / fps) * 1000;
  const scene = [...scenes].reverse().find((s) => s.startMs <= now) ?? scenes[0];
  if (scene.kind === "end") return null; // kartu penutup punya teks sendiri
  const hi = g.a === "#FFFFFF" ? g.p : g.a;
  const pop = Math.min(1, 0.85 + frame * 0.05);
  const words = page.tokens.map((t, i) => {
    const active = t.fromMs <= now && t.toMs > now;
    if (g.sub === "karaoke") {
      return (
        <span key={i} style={{ color: active ? "#111" : "#fff", background: active ? hi : "transparent", borderRadius: 10, padding: "0 8px" }}>
          {t.text.trim()}{" "}
        </span>
      );
    }
    return (
      <span key={i} style={{ color: active ? hi : g.sub === "box" ? "#fff" : "#fff" }}>
        {t.text}
      </span>
    );
  });
  // posisi: kartu besar di tengah → subtitle sedikit lebih bawah
  const top = scene.card && scene.card.type !== "skor" && scene.card.type !== "form" ? 1420 : 1290;
  const base: React.CSSProperties = {
    position: "absolute", top, left: 80, right: 80, textAlign: "center", fontFamily: "Inter", fontWeight: 900,
    fontSize: 52, lineHeight: 1.22, textTransform: "uppercase", scale: pop,
  };
  if (g.sub === "box") {
    return (
      <div style={{ ...base }}>
        <span style={{ background: g.p, color: "#fff", padding: "6px 16px", boxDecorationBreak: "clone", WebkitBoxDecorationBreak: "clone", lineHeight: 1.45 }}>
          {page.tokens.map((t, i) => (
            <span key={i} style={{ color: t.fromMs <= now && t.toMs > now ? "#111" : "#fff", background: t.fromMs <= now && t.toMs > now ? "#fff" : "transparent" }}>{t.text}</span>
          ))}
        </span>
      </div>
    );
  }
  if (g.sub === "bar") {
    return (
      <div style={{ ...base, left: 0, right: 0, background: "rgba(0,0,0,.72)", borderTop: `6px solid ${g.p}`, padding: "18px 70px 22px", fontSize: 48 }}>
        {words}
      </div>
    );
  }
  if (g.sub === "card") {
    return (
      <div style={{ ...base, left: 90, right: 90, background: "rgba(10,10,10,.82)", border: `2px solid ${g.p}`, borderRadius: 18, padding: "16px 24px", fontSize: 46, fontWeight: 800 }}>
        {words}
      </div>
    );
  }
  return (
    <div style={{ ...base, WebkitTextStroke: "7px #000", paintOrder: "stroke fill", textShadow: "0 4px 14px rgba(0,0,0,.8)" }}>
      {words}
    </div>
  );
};
