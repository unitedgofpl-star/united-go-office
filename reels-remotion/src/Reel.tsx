import { Audio } from "@remotion/media";
import React from "react";
import {
  AbsoluteFill,
  Easing,
  interpolate,
  Sequence,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { Background } from "./Background";
import { Captions } from "./Captions";
import "./fonts";
import { RED, ReelProps, YELLOW } from "./types";

const FADE = 8; // frame crossfade latar antar adegan

export const Reel: React.FC<ReelProps> = ({ handle, chip, scenes, captions, audio, music, musicVolume }) => {
  const { fps } = useVideoConfig();
  const f = (ms: number) => Math.round((ms / 1000) * fps);

  return (
    <AbsoluteFill style={{ backgroundColor: "#000" }}>
      {/* 1. latar tiap adegan (crossfade halus) */}
      {scenes.map((s, i) => {
        const from = Math.max(0, f(s.startMs) - (i > 0 ? FADE : 0));
        const dur = f(s.durMs) + (i > 0 ? FADE : 0) + (i < scenes.length - 1 ? 2 : 0);
        return (
          <Sequence key={`bg${i}`} name={`Latar ${i}`} from={from} durationInFrames={dur} layout="absolute-fill">
            <FadeIn frames={i > 0 ? FADE : 0}>
              <Background
                media={s.media}
                kind={s.kind}
                durationInFrames={dur}
                word={(s.title.split(" ")[0] || "UNITED").replace(/[^\w]/g, "")}
                seed={i}
              />
            </FadeIn>
          </Sequence>
        );
      })}

      {/* 2. judul & elemen grafis tiap adegan */}
      {scenes.map((s, i) => (
        <Sequence key={`tx${i}`} name={`Teks ${i}`} from={f(s.startMs)} durationInFrames={f(s.durMs)} layout="absolute-fill">
          {s.kind === "hook" ? <HookTitle title={s.title} chip={chip} /> : null}
          {s.kind === "body" ? <BodyTitle title={s.title} n={s.n ?? i} /> : null}
          {s.kind === "end" ? <EndCard title={s.title} handle={handle} /> : null}
          {i > 0 ? <Flash /> : null}
          {s.credit ? <Credit text={s.credit} /> : null}
        </Sequence>
      ))}

      {/* 3. teks karaoke */}
      <Captions captions={captions} scenes={scenes} />

      {/* 4. logo + progress bar */}
      <Brand handle={handle} />

      {audio ? <Audio src={staticFile(audio)} /> : null}
      {music ? <Audio src={staticFile(music)} volume={audio ? musicVolume : musicVolume * 3} loop /> : null}
    </AbsoluteFill>
  );
};

const FadeIn: React.FC<{ frames: number; children: React.ReactNode }> = ({ frames, children }) => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill
      style={{
        opacity: frames ? interpolate(frame, [0, frames], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }) : 1,
      }}
    >
      {children}
    </AbsoluteFill>
  );
};

// kilatan putih tipis di setiap pergantian adegan (gaya FYP)
const Flash: React.FC = () => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#fff",
        opacity: interpolate(frame, [0, 5], [0.28, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }),
      }}
    />
  );
};

const words = (t: string) => t.toUpperCase().split(/\s+/).filter(Boolean);

// kata terakhir kuning, sisanya putih
const TwoTone: React.FC<{ text: string }> = ({ text }) => {
  const w = words(text);
  return (
    <>
      {w.map((x, i) => (
        <span key={i} style={{ color: i === w.length - 1 && w.length > 1 ? YELLOW : "#fff" }}>
          {x}
          {i < w.length - 1 ? " " : ""}
        </span>
      ))}
    </>
  );
};

const titleStyle: React.CSSProperties = {
  fontFamily: "Anton",
  textTransform: "uppercase",
  textAlign: "center",
  lineHeight: 1.0,
  WebkitTextStroke: "10px #000",
  paintOrder: "stroke fill",
  textShadow: "0 12px 30px rgba(0,0,0,0.7)",
};

const HookTitle: React.FC<{ title: string; chip: string }> = ({ title, chip }) => {
  const frame = useCurrentFrame();
  const shake = frame < 12 ? Math.sin(frame * 2.7) * (12 - frame) * 0.9 : 0;
  const size = title.length > 26 ? 128 : 150;
  return (
    <AbsoluteFill>
      <div
        style={{
          position: "absolute",
          top: 560,
          left: "50%",
          translate: "-50% 0",
          backgroundColor: RED,
          padding: "8px 28px 12px",
          fontFamily: "Anton",
          fontSize: 50,
          color: "#fff",
          letterSpacing: 2,
          transform: "skewX(-10deg)",
          boxShadow: "8px 8px 0 #000",
          scale: interpolate(frame, [0, 6], [0, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
            easing: Easing.bezier(0.34, 1.56, 0.64, 1),
            output: "perceptual-scale",
          }),
        }}
      >
        {chip}
      </div>
      <div
        style={{
          ...titleStyle,
          position: "absolute",
          top: 680,
          left: 60,
          right: 60,
          fontSize: size,
          translate: `${shake}px ${shake * 0.6}px`,
          scale: interpolate(frame, [0, 7], [1.6, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
            easing: Easing.bezier(0.16, 1, 0.3, 1),
            output: "perceptual-scale",
          }),
          opacity: interpolate(frame, [0, 3], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }),
        }}
      >
        <TwoTone text={title} />
      </div>
    </AbsoluteFill>
  );
};

// Judul adegan isi diletakkan di sepertiga bawah → wajah di bagian atas/tengah foto tetap bersih.
const BodyTitle: React.FC<{ title: string; n: number }> = ({ title, n }) => {
  const frame = useCurrentFrame();
  if (!title) return null;
  const size = title.length > 24 ? 96 : 112;
  const ease = { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.16, 1, 0.3, 1) } as const;
  return (
    <AbsoluteFill>
      <div
        style={{
          position: "absolute",
          top: 1150,
          left: 70,
          backgroundColor: YELLOW,
          color: "#111",
          fontFamily: "Anton",
          fontSize: 54,
          padding: "2px 20px 8px",
          transform: "skewX(-10deg)",
          boxShadow: "6px 6px 0 #000",
          translate: interpolate(frame, [0, 8], ["-300px 0px", "0px 0px"], ease),
        }}
      >
        #{String(n).padStart(2, "0")}
      </div>
      <div
        style={{
          ...titleStyle,
          textAlign: "left",
          position: "absolute",
          top: 1240,
          left: 70,
          right: 60,
          fontSize: size,
          translate: interpolate(frame, [2, 11], ["0px 60px", "0px 0px"], ease),
          opacity: interpolate(frame, [2, 7], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }),
        }}
      >
        <TwoTone text={title} />
      </div>
      <div
        style={{
          position: "absolute",
          top: 1222,
          left: 70,
          height: 10,
          width: interpolate(frame, [4, 14], [0, 420], ease),
          backgroundColor: RED,
          transform: "skewX(-20deg)",
        }}
      />
    </AbsoluteFill>
  );
};

const EndCard: React.FC<{ title: string; handle: string }> = ({ title, handle }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = (d: number) =>
    interpolate(frame, [d, d + 8], [0.6, 1], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
      easing: Easing.bezier(0.34, 1.56, 0.64, 1),
      output: "perceptual-scale",
    });
  const fade = (d: number) => interpolate(frame, [d, d + 5], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", top: 470, width: "100%", textAlign: "center", fontFamily: "Kaushan", fontSize: 96, color: YELLOW, rotate: "-4deg", textShadow: "0 6px 0 #000", scale: pop(0), opacity: fade(0) }}>
        Follow
      </div>
      <div style={{ ...titleStyle, position: "absolute", top: 600, width: "100%", fontSize: 120, color: "#fff", scale: pop(4), opacity: fade(4) }}>
        {handle}
      </div>
      <div style={{ ...titleStyle, position: "absolute", top: 860, left: 70, right: 70, fontSize: 92, scale: pop(10), opacity: fade(10) }}>
        <TwoTone text={title} />
      </div>
      <div
        style={{
          position: "absolute",
          top: 1200,
          left: "50%",
          translate: "-50% 0",
          backgroundColor: RED,
          color: "#fff",
          fontFamily: "Inter",
          fontWeight: 900,
          fontSize: 46,
          padding: "16px 34px",
          borderRadius: 999,
          whiteSpace: "nowrap",
          boxShadow: "0 10px 0 #000",
          opacity: fade(16),
          scale: 1 + 0.05 * Math.sin((frame / fps) * Math.PI * 3),
        }}
      >
        💬 KOMEN DI BAWAH
      </div>
    </AbsoluteFill>
  );
};

const Credit: React.FC<{ text: string }> = ({ text }) => (
  <div
    style={{
      position: "absolute",
      top: 40,
      right: 36,
      maxWidth: 560,
      textAlign: "right",
      fontFamily: "Inter",
      fontWeight: 800,
      fontSize: 22,
      color: "rgba(255,255,255,0.9)",
      textShadow: "0 2px 4px #000",
    }}
  >
    {text.slice(0, 80)}
  </div>
);

const Brand: React.FC<{ handle: string }> = ({ handle }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: 12, backgroundColor: "rgba(40,40,40,0.8)" }} />
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          height: 12,
          width: `${((frame + 1) / durationInFrames) * 100}%`,
          backgroundColor: YELLOW,
        }}
      />
      <div style={{ position: "absolute", top: 72, left: 44 }}>
        <div
          style={{
            display: "inline-block",
            backgroundColor: RED,
            padding: "6px 18px 10px",
            fontFamily: "Anton",
            fontSize: 46,
            color: "#fff",
            transform: "skewX(-10deg)",
            boxShadow: "6px 6px 0 #000",
          }}
        >
          UNITED <span style={{ color: YELLOW }}>GO</span>
        </div>
        <div style={{ marginTop: 12, fontFamily: "Inter", fontWeight: 800, fontSize: 30, color: "#fff", textShadow: "0 2px 6px #000" }}>
          {handle}
        </div>
      </div>
    </AbsoluteFill>
  );
};
