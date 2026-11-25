import { Audio } from "@remotion/media";
import React from "react";
import { AbsoluteFill, Easing, interpolate, Sequence, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { FormCard, ScoreCard } from "./Cards";
import "./fonts";
import { Shots } from "./Shots";
import { Subtitles } from "./Subtitles";
import { RED, ReelProps, YELLOW } from "./types";

// FORMAT BARU (ala kanal berita bola Shorts): visual penuh layar, potongan cepat,
// subtitle rapi, kartu skor & daftar hasil laga, logo kecil di pojok.
export const News: React.FC<ReelProps> = ({ handle, chip, headline, scenes, captions, audio, music, musicVolume }) => {
  const { fps } = useVideoConfig();
  const f = (ms: number) => Math.round((ms / 1000) * fps);

  return (
    <AbsoluteFill style={{ backgroundColor: "#000" }}>
      {scenes.map((s, i) => {
        const from = f(s.startMs);
        const dur = Math.max(1, f(s.durMs) + (i < scenes.length - 1 ? 1 : 0));
        return (
          <Sequence key={i} name={`Adegan ${i} ${s.kind}`} from={from} durationInFrames={dur} layout="absolute-fill">
            <Shots media={s.media} kind={s.kind} seed={i} hasCard={s.card?.type ?? null} />
            {s.card?.type === "skor" ? <ScoreCard card={s.card} /> : null}
            {s.card?.type === "form" ? <FormCard card={s.card} /> : null}
            {s.kind === "hook" ? <HookBanner text={headline || s.title} chip={chip} /> : null}
            {s.kind === "end" ? <EndCard title={s.title} handle={handle} /> : null}
            {i > 0 ? <CutFlash /> : null}
            {s.credit && s.kind !== "end" ? <Credit text={s.credit} /> : null}
          </Sequence>
        );
      })}
      <Subtitles captions={captions} scenes={scenes} />
      <Logo />
      {audio ? <Audio src={staticFile(audio)} /> : null}
      {music ? <Audio src={staticFile(music)} volume={audio ? musicVolume : musicVolume * 3} loop /> : null}
    </AbsoluteFill>
  );
};

const CutFlash: React.FC = () => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill
      style={{ backgroundColor: "#fff", opacity: interpolate(frame, [0, 3], [0.22, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }) }}
    />
  );
};

// Judul pembuka singkat (2-4 kata) — muncul 2,5 detik pertama
const HookBanner: React.FC<{ text: string; chip: string }> = ({ text, chip }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const out = interpolate(frame, [2.4 * fps, 2.4 * fps + 6], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const words = text.toUpperCase().split(/\s+/).filter(Boolean);
  return (
    <div style={{ position: "absolute", top: 190, left: 60, right: 60, textAlign: "center", opacity: out }}>
      <div
        style={{
          display: "inline-block",
          background: YELLOW,
          color: "#111",
          fontFamily: "Inter",
          fontWeight: 900,
          fontSize: 32,
          letterSpacing: 3,
          padding: "6px 18px",
          marginBottom: 14,
          transform: "skewX(-10deg)",
          scale: interpolate(frame, [0, 6], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.34, 1.56, 0.64, 1) }),
        }}
      >
        {chip}
      </div>
      <div
        style={{
          fontFamily: "Anton",
          fontSize: words.join(" ").length > 22 ? 104 : 124,
          lineHeight: 1.02,
          color: "#fff",
          WebkitTextStroke: "10px #000",
          paintOrder: "stroke fill",
          textShadow: "0 10px 30px rgba(0,0,0,.6)",
          scale: interpolate(frame, [0, 7], [1.5, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.16, 1, 0.3, 1) }),
        }}
      >
        {words.map((w, i) => (
          <span key={i} style={{ color: i === words.length - 1 && words.length > 1 ? YELLOW : "#fff" }}>
            {w}
            {i < words.length - 1 ? " " : ""}
          </span>
        ))}
      </div>
    </div>
  );
};

const EndCard: React.FC<{ title: string; handle: string }> = ({ title, handle }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = (d: number) =>
    interpolate(frame, [d, d + 8], [0.6, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.34, 1.56, 0.64, 1) });
  const fade = (d: number) => interpolate(frame, [d, d + 5], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const stroke = { WebkitTextStroke: "9px #000", paintOrder: "stroke fill" } as const;
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", top: 560, left: 70, right: 70, textAlign: "center", fontFamily: "Anton", fontSize: 108, lineHeight: 1.03, color: "#fff", ...stroke, scale: pop(0), opacity: fade(0) }}>
        {title.toUpperCase()}
      </div>
      <div style={{ position: "absolute", top: 1020, width: "100%", textAlign: "center", opacity: fade(8) }}>
        <span style={{ background: RED, color: "#fff", fontFamily: "Inter", fontWeight: 900, fontSize: 46, padding: "16px 34px", borderRadius: 999, whiteSpace: "nowrap", boxShadow: "0 10px 0 #000", display: "inline-block", scale: 1 + 0.05 * Math.sin((frame / fps) * Math.PI * 3) }}>
          💬 JAWAB DI KOMENTAR
        </span>
      </div>
      <div style={{ position: "absolute", top: 1200, width: "100%", textAlign: "center", fontFamily: "Inter", fontWeight: 900, fontSize: 50, color: YELLOW, ...stroke, opacity: fade(14) }}>
        FOLLOW {handle.toUpperCase()}
      </div>
    </AbsoluteFill>
  );
};

const Credit: React.FC<{ text: string }> = ({ text }) => (
  <div style={{ position: "absolute", bottom: 70, left: 0, right: 0, textAlign: "center", fontFamily: "Inter", fontWeight: 800, fontSize: 20, color: "rgba(255,255,255,.75)", textShadow: "0 2px 4px #000" }}>
    {text.slice(0, 90)}
  </div>
);

const Logo: React.FC = () => (
  <div style={{ position: "absolute", top: 64, left: 46, opacity: 0.92 }}>
    <div style={{ fontFamily: "Anton", fontSize: 40, lineHeight: 0.95, color: "#fff", textShadow: "0 3px 8px rgba(0,0,0,.7)", letterSpacing: 1 }}>
      UNITED
      <br />
      <span style={{ color: YELLOW }}>GO</span>
    </div>
  </div>
);
