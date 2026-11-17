import { createTikTokStyleCaptions } from "@remotion/captions";
import type { Caption, TikTokPage } from "@remotion/captions";
import React, { useMemo } from "react";
import { AbsoluteFill, Easing, interpolate, Sequence, useCurrentFrame, useVideoConfig } from "remotion";
import { RED, Scene, YELLOW } from "./types";

const SWITCH_MS = 950;

// Teks karaoke gaya TikTok: 1-3 kata per halaman, kata yang sedang diucapkan diberi kotak merah + teks kuning.
export const Captions: React.FC<{ captions: Caption[]; scenes: Scene[] }> = ({ captions, scenes }) => {
  const { fps } = useVideoConfig();
  const { pages } = useMemo(
    () => createTikTokStyleCaptions({ captions, combineTokensWithinMilliseconds: SWITCH_MS }),
    [captions],
  );

  return (
    <AbsoluteFill>
      {pages.map((page, index) => {
        const next = pages[index + 1] ?? null;
        const startFrame = Math.round((page.startMs / 1000) * fps);
        const endFrame = Math.round(
          Math.min(next ? (next.startMs / 1000) * fps : Infinity, ((page.startMs + SWITCH_MS * 1.6) / 1000) * fps),
        );
        if (endFrame - startFrame <= 0) return null;
        return (
          <Sequence key={index} from={startFrame} durationInFrames={endFrame - startFrame} layout="none">
            <CaptionPage page={page} scenes={scenes} />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};

const CaptionPage: React.FC<{ page: TikTokPage; scenes: Scene[] }> = ({ page, scenes }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const now = page.startMs + (frame / fps) * 1000;
  // posisi mengikuti adegan yang sedang tampil (judul isi di 1150-1480 → teks karaoke di bawahnya)
  const scene = [...scenes].reverse().find((s) => s.startMs <= now) ?? scenes[0];
  const top = scene.kind === "hook" ? 1230 : scene.kind === "end" ? 1420 : 1580;
  const chars = page.tokens.reduce((n, t) => n + t.text.trim().length, 0);
  const fontSize = chars > 22 ? 64 : chars > 16 ? 72 : 82;

  return (
    <div
      style={{
        position: "absolute",
        top,
        left: 50,
        right: 50,
        display: "flex",
        flexWrap: "wrap",
        justifyContent: "center",
        gap: "6px 18px",
        scale: interpolate(frame, [0, 4], [0.82, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
          easing: Easing.bezier(0.34, 1.56, 0.64, 1),
          output: "perceptual-scale",
        }),
      }}
    >
      {page.tokens.map((t, i) => {
        const active = t.fromMs <= now && t.toMs > now;
        return (
          <span
            key={`${t.fromMs}-${i}`}
            style={{
              fontFamily: "Inter",
              fontWeight: 900,
              fontSize,
              lineHeight: 1.15,
              textTransform: "uppercase",
              color: active ? YELLOW : "#FFFFFF",
              backgroundColor: active ? RED : "transparent",
              borderRadius: 16,
              padding: "2px 14px 6px",
              WebkitTextStroke: active ? "0px" : "3px #000",
              paintOrder: "stroke fill",
              textShadow: "0 6px 18px rgba(0,0,0,0.65)",
              boxShadow: active ? "0 8px 0 rgba(0,0,0,0.5)" : "none",
              rotate: active ? "-2deg" : "0deg",
            }}
          >
            {t.text.trim()}
          </span>
        );
      })}
    </div>
  );
};
