import { createTikTokStyleCaptions } from "@remotion/captions";
import type { Caption, TikTokPage } from "@remotion/captions";
import React, { useMemo } from "react";
import { AbsoluteFill, Sequence, useCurrentFrame, useVideoConfig } from "remotion";
import { Scene, YELLOW } from "./types";

const COMBINE_MS = 1700; // ±5-8 kata per baris, gaya subtitle berita

// Subtitle kecil & rapi di tengah-bawah (seperti kanal berita bola), kata yang diucapkan menyala kuning.
export const Subtitles: React.FC<{ captions: Caption[]; scenes: Scene[] }> = ({ captions, scenes }) => {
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
            <Line page={page} scenes={scenes} />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};

const Line: React.FC<{ page: TikTokPage; scenes: Scene[] }> = ({ page, scenes }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const now = page.startMs + (frame / fps) * 1000;
  const scene = [...scenes].reverse().find((s) => s.startMs <= now) ?? scenes[0];
  if (scene.kind === "end") return null; // kartu penutup punya teks sendiri
  return (
    <div
      style={{
        position: "absolute",
        top: 1290,
        left: 90,
        right: 90,
        textAlign: "center",
        fontFamily: "Inter",
        fontWeight: 900,
        fontSize: 52,
        lineHeight: 1.22,
        textTransform: "uppercase",
        color: "#fff",
        WebkitTextStroke: "7px #000",
        paintOrder: "stroke fill",
        textShadow: "0 4px 14px rgba(0,0,0,.8)",
      }}
    >
      {page.tokens.map((t, i) => {
        const active = t.fromMs <= now && t.toMs > now;
        return (
          <span key={`${t.fromMs}-${i}`} style={{ color: active ? YELLOW : "#fff" }}>
            {t.text}
          </span>
        );
      })}
    </div>
  );
};
