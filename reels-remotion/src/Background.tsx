import { Video } from "@remotion/media";
import React from "react";
import {
  AbsoluteFill,
  Easing,
  Img,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { INK, Media, RED } from "./types";

// Latar satu adegan: foto (zoom pelan ke arah WAJAH, tidak pernah memotong wajah),
// klip video stok, atau latar desain merah-hitam.
export const Background: React.FC<{
  media: Media;
  kind: "hook" | "body" | "end";
  durationInFrames: number;
  word: string;
  seed: number;
}> = ({ media, kind, durationInFrames, word, seed }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const fx = media.x ?? 50;
  const fy = media.y ?? 30;
  const dir = seed % 2 === 0 ? 1 : -1;

  let content: React.ReactNode;
  if (media.type === "photo" && media.src) {
    const blurEnd = kind === "end";
    content = (
      <AbsoluteFill
        style={{
          filter: blurEnd ? "blur(26px) brightness(0.6)" : "contrast(1.06) saturate(1.12)",
          scale: blurEnd ? 1.15 : 1,
        }}
      >
        <Img
          src={staticFile(media.src)}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            objectPosition: `${fx}% ${fy}%`,
            transformOrigin: `${fx}% ${fy}%`,
            scale:
              kind === "hook"
                ? interpolate(frame, [0, 0.5 * fps, durationInFrames], [1.28, 1.06, 1.14], {
                    extrapolateLeft: "clamp",
                    extrapolateRight: "clamp",
                    easing: [Easing.bezier(0.16, 1, 0.3, 1), Easing.linear],
                  })
                : interpolate(frame, [0, durationInFrames], [1.02, 1.13], {
                    extrapolateLeft: "clamp",
                    extrapolateRight: "clamp",
                  }),
            translate: interpolate(frame, [0, durationInFrames], [`${-14 * dir}px 0px`, `${14 * dir}px 0px`], {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
            }),
          }}
        />
      </AbsoluteFill>
    );
  } else if (media.type === "clip" && media.src) {
    content = (
      <AbsoluteFill style={{ filter: kind === "end" ? "blur(22px) brightness(0.6)" : "contrast(1.07) saturate(1.15)" }}>
        <Video
          src={staticFile(media.src)}
          muted
          loop
          playbackRate={kind === "hook" ? 1 : 0.85}
          objectFit="cover"
          style={{
            width: "100%",
            height: "100%",
            scale: interpolate(frame, [0, durationInFrames], [1.0, 1.08], {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
            }),
          }}
        />
      </AbsoluteFill>
    );
  } else {
    content = <DesignBg word={word} seed={seed} />;
  }

  const dim = kind === "hook" ? 0.38 : kind === "end" ? 0.45 : 0.12;
  return (
    <AbsoluteFill style={{ backgroundColor: INK }}>
      {content}
      <AbsoluteFill style={{ backgroundColor: `rgba(0,0,0,${dim})` }} />
      {/* bayangan atas & bawah agar teks selalu terbaca, wajah di tengah tetap terang */}
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(180deg, rgba(0,0,0,0.72) 0%, rgba(0,0,0,0) 22%, rgba(0,0,0,0) 50%, rgba(0,0,0,0.55) 64%, rgba(0,0,0,0.92) 100%)",
        }}
      />
      <AbsoluteFill
        style={{ background: "radial-gradient(ellipse at 50% 42%, rgba(0,0,0,0) 55%, rgba(0,0,0,0.5) 100%)" }}
      />
    </AbsoluteFill>
  );
};

const DesignBg: React.FC<{ word: string; seed: number }> = ({ word, seed }) => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(180deg, #7a0a10 0%, #2a0306 55%, ${INK} 100%)`,
        overflow: "hidden",
      }}
    >
      <AbsoluteFill
        style={{
          background:
            "repeating-conic-gradient(from 180deg at 50% -10%, rgba(255,255,255,0.07) 0deg 4deg, transparent 4deg 11deg)",
          rotate: `${interpolate(frame, [0, 300], [0, 6 * (seed % 2 ? 1 : -1)])}deg`,
          scale: 1.4,
        }}
      />
      <div
        style={{
          position: "absolute",
          top: 640,
          width: "100%",
          textAlign: "center",
          fontFamily: "Anton",
          fontSize: 400,
          color: "transparent",
          WebkitTextStroke: "4px rgba(255,255,255,0.14)",
          translate: `${interpolate(frame, [0, 300], [40, -40])}px 0px`,
        }}
      >
        {word.toUpperCase().slice(0, 7)}
      </div>
      {[0, 1, 2, 3, 4, 5].map((i) => (
        <div
          key={i}
          style={{
            position: "absolute",
            left: -200,
            right: -200,
            top: 1500 + i * 70,
            height: 26,
            backgroundColor: RED,
            opacity: 0.8,
            rotate: "-12deg",
          }}
        />
      ))}
    </AbsoluteFill>
  );
};
