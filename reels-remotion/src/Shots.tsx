import { Video } from "@remotion/media";
import React from "react";
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { INK, Media, RED } from "./types";

// Gaya kanal berita bola: gambar penuh layar dengan POTONGAN CEPAT (±2 detik) —
// close-up wajah → lebar → sedang, berganti mendadak, tiap potongan ada gerak pelan.
const SHOT_SEC = 2.1;
const FRAMING = [
  { s: 1.6, label: "close" },
  { s: 1.0, label: "wide" },
  { s: 1.28, label: "mid" },
];

export const Shots: React.FC<{
  media: Media;
  kind: "hook" | "body" | "end";
  seed: number;
  hasCard?: string | null;
  shotSec?: number;
  grade?: string;
  p?: string;
  word?: string;
}> = ({ media: base, kind, seed, hasCard, shotSec = SHOT_SEC, grade = "contrast(1.08) saturate(1.12)", p = RED, word = "UNITED" }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const shotFrames = Math.round(shotSec * fps);
  // kartu besar di tengah (profil, kutipan, transfer, angka) → foto jadi latar redup
  const dimmed = !!hasCard && hasCard !== "skor" && hasCard !== "form";
  const shot = Math.floor(frame / shotFrames);
  // dua foto dalam satu adegan → bergantian tiap potongan (foto ke-2 di potongan genap)
  const media: Media = base.alt && shot % 2 === 1 ? base.alt : base;
  const local = frame - shot * shotFrames;
  const fr = FRAMING[(shot + seed) % FRAMING.length];
  const drift = interpolate(local, [0, shotFrames], [0, 0.05], { extrapolateRight: "clamp" });
  const dir = (shot + seed) % 2 ? 1 : -1;
  const fx = media.x ?? 50;
  const fy = media.y ?? 30;
  // kartu skor menutupi bagian atas → foto digeser turun supaya wajah tetap terlihat
  const push = hasCard === "skor" ? 300 : 0;
  const end = kind === "end";

  let content: React.ReactNode;
  if (media.type === "photo" && media.src) {
    const scale = (hasCard === "skor" ? Math.max(1.12, fr.s * 0.8) : fr.s) + drift;
    content = (
      <Img
        src={staticFile(media.src)}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          objectPosition: `${fx}% ${fy}%`,
          transformOrigin: `${fx}% ${fy}%`,
          scale: end ? 1.15 : scale,
          translate: `${dir * local * 0.25}px ${push}px`,
          filter: end ? "blur(24px) brightness(0.55)" : dimmed ? `${grade} blur(6px) brightness(0.5)` : grade,
        }}
      />
    );
  } else if (media.type === "cutout" && media.src) {
    // foto resmi pemain (latar transparan): berdiri di atas latar bergaya + nama samar di belakang
    const zoom = 1 + drift + (shot % 2 ? 0.08 : 0);
    content = (
      <AbsoluteFill>
        <Plain seed={seed} p={p} word={word} />
        <AbsoluteFill style={{ background: `radial-gradient(circle at 50% 45%, ${p}66 0%, transparent 55%)` }} />
        <Img
          src={staticFile(media.src)}
          style={{
            position: "absolute",
            left: "50%",
            top: hasCard === "skor" ? 620 : 330,
            width: 1000,
            height: 1000,
            objectFit: "contain",
            objectPosition: "50% 100%",
            translate: "-50% 0",
            scale: end ? 1 : zoom,
            transformOrigin: "50% 100%",
            filter: end ? "blur(18px) brightness(0.55)" : dimmed ? "blur(6px) brightness(0.5)" : "drop-shadow(0 30px 40px rgba(0,0,0,.6))",
          }}
        />
      </AbsoluteFill>
    );
  } else if (media.type === "clip" && media.src) {
    const scale = (shot % 2 ? 1.2 : 1.0) + drift;
    content = (
      <AbsoluteFill style={{ filter: end ? "blur(20px) brightness(0.55)" : dimmed ? `${grade} blur(6px) brightness(0.5)` : grade }}>
        <Video
          src={staticFile(media.src)}
          muted
          loop
          objectFit="cover"
          style={{ width: "100%", height: "100%", scale, translate: `0px ${push}px` }}
        />
      </AbsoluteFill>
    );
  } else {
    content = <Plain seed={seed} p={p} word={word} />;
  }

  return (
    <AbsoluteFill style={{ backgroundColor: INK, overflow: "hidden" }}>
      {content}
      {/* gradasi tipis: atas untuk logo, bawah untuk subtitle — wajah di tengah tetap terang */}
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(180deg, rgba(0,0,0,0.45) 0%, rgba(0,0,0,0) 14%, rgba(0,0,0,0) 52%, rgba(0,0,0,0.55) 72%, rgba(0,0,0,0.85) 100%)",
        }}
      />
    </AbsoluteFill>
  );
};

const Plain: React.FC<{ seed: number; p: string; word: string }> = ({ seed, p, word }) => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{ background: `linear-gradient(160deg, ${p} 0%, #1a1a1a 60%, ${INK} 100%)` }}>
      <AbsoluteFill
        style={{
          background: "repeating-linear-gradient(115deg, rgba(255,255,255,0.05) 0 18px, transparent 18px 46px)",
          translate: `${interpolate(frame, [0, 300], [0, 80 * (seed % 2 ? 1 : -1)])}px 0px`,
        }}
      />
      <div
        style={{
          position: "absolute",
          inset: 0,
          display: "grid",
          placeItems: "center",
          fontFamily: "Anton",
          fontSize: 260,
          color: "transparent",
          WebkitTextStroke: "4px rgba(255,255,255,0.12)",
          rotate: "-8deg",
        }}
      >
        {word}
      </div>
      <div style={{ position: "absolute", left: -100, right: -100, top: 1480, height: 30, background: p, rotate: "-8deg" }} />
    </AbsoluteFill>
  );
};
