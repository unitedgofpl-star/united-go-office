import { Audio } from "@remotion/media";
import React from "react";
import { AbsoluteFill, Easing, Img, interpolate, Sequence, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { FormCard, ScoreCard } from "./Cards";
import { NumberCard, PlayerCard, PollEnd, QuoteCard, TransferCard } from "./Cards2";
import "./fonts";
import { Shots } from "./Shots";
import { Subtitles } from "./Subtitles";
import { Gaya, gayaOf } from "./themes";
import { ReelProps, Scene } from "./types";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const ease = { ...clamp, easing: Easing.bezier(0.16, 1, 0.3, 1) } as const;

// Video berita MU dengan 5 GAYA yang dipilih sesuai isi:
// berita · breaking · laga · transfer · debat — warna, potongan, subtitle, pembuka & kartu berbeda.
export const News: React.FC<ReelProps> = ({ gaya, poll, handle, chip, headline, scenes, captions, audio, music, musicVolume }) => {
  const g = gayaOf(gaya);
  const { fps } = useVideoConfig();
  const f = (ms: number) => Math.round((ms / 1000) * fps);

  return (
    <AbsoluteFill style={{ backgroundColor: g.ink }}>
      {scenes.map((s, i) => {
        const from = f(s.startMs);
        const dur = Math.max(1, f(s.durMs) + (i < scenes.length - 1 ? 1 : 0));
        return (
          <Sequence key={i} name={`Adegan ${i} ${s.kind}`} from={from} durationInFrames={dur} layout="absolute-fill">
            <Transition g={g} first={i === 0}>
              <Shots
                media={s.media}
                kind={s.kind}
                seed={i}
                hasCard={s.card?.type ?? null}
                shotSec={g.shotSec}
                grade={g.grade}
                p={g.p}
                word={(s.title.split(" ")[0] || "UNITED").replace(/[^\w]/g, "").toUpperCase() || "UNITED"}
              />
            </Transition>
            <SceneCard s={s} g={g} />
            {s.kind === "hook" ? <Hook g={g} text={headline || s.title} chip={chip} /> : null}
            {s.kind === "end" ? <EndCard g={g} title={s.title} handle={handle} poll={poll} /> : null}
            {s.credit && s.kind !== "end" ? <Credit text={s.credit} /> : null}
          </Sequence>
        );
      })}
      <Subtitles captions={captions} scenes={scenes} g={g} />
      {g.ticker ? <Ticker g={g} /> : null}
      <Frame g={g} />
      <Logo />
      {audio ? <Audio src={staticFile(audio)} /> : null}
      {music ? <Audio src={staticFile(music)} volume={audio ? musicVolume : musicVolume * 3} loop /> : null}
    </AbsoluteFill>
  );
};

const SceneCard: React.FC<{ s: Scene; g: Gaya }> = ({ s, g }) => {
  const c = s.card;
  if (!c) return null;
  if (c.type === "skor") return <ScoreCard card={c} />;
  if (c.type === "form") return <FormCard card={c} />;
  if (c.type === "pemain") return <PlayerCard card={c} g={g} />;
  if (c.type === "kutipan") return <QuoteCard card={c} g={g} />;
  if (c.type === "transfer") return <TransferCard card={c} g={g} />;
  if (c.type === "angka") return <NumberCard card={c} g={g} />;
  return null;
};

// Transisi antar adegan, beda tiap gaya
const Transition: React.FC<{ g: Gaya; first: boolean; children: React.ReactNode }> = ({ g, first, children }) => {
  const frame = useCurrentFrame();
  if (first) return <AbsoluteFill>{children}</AbsoluteFill>;
  if (g.cut === "wipe") {
    const x = interpolate(frame, [0, 8], [100, 0], ease);
    return <AbsoluteFill style={{ clipPath: `inset(0 0 0 ${x}%)` }}>{children}</AbsoluteFill>;
  }
  if (g.cut === "slide") {
    return <AbsoluteFill style={{ translate: `${interpolate(frame, [0, 8], [1080, 0], ease)}px 0px` }}>{children}</AbsoluteFill>;
  }
  if (g.cut === "zoom") {
    return (
      <AbsoluteFill style={{ scale: interpolate(frame, [0, 10], [1.35, 1], ease), opacity: interpolate(frame, [0, 6], [0, 1], clamp) }}>
        {children}
      </AbsoluteFill>
    );
  }
  if (g.cut === "glitch") {
    const on = frame < 6;
    return (
      <AbsoluteFill style={{ translate: on ? `${(frame % 2 ? -1 : 1) * 24}px 0px` : "0px 0px", filter: on ? "hue-rotate(90deg) saturate(2)" : "none" }}>
        {children}
        {on ? <AbsoluteFill style={{ background: "repeating-linear-gradient(0deg, rgba(255,0,0,.25) 0 6px, transparent 6px 18px)" }} /> : null}
      </AbsoluteFill>
    );
  }
  // flash
  return (
    <AbsoluteFill>
      {children}
      <AbsoluteFill style={{ backgroundColor: "#fff", opacity: interpolate(frame, [0, 3], [0.22, 0], clamp) }} />
    </AbsoluteFill>
  );
};

// Pembuka (2,5 detik pertama), beda tiap gaya
const Hook: React.FC<{ g: Gaya; text: string; chip: string }> = ({ g, text, chip }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const out = interpolate(frame, [2.4 * fps, 2.4 * fps + 6], [1, 0], clamp);
  const words = text.toUpperCase().split(/\s+/).filter(Boolean);
  const hi = g.a === "#FFFFFF" ? g.p : g.a;
  const big = (size: number): React.CSSProperties => ({
    fontFamily: "Anton", fontSize: words.join(" ").length > 22 ? size * 0.84 : size, lineHeight: 1.02, color: "#fff",
    WebkitTextStroke: "10px #000", paintOrder: "stroke fill", textShadow: "0 10px 30px rgba(0,0,0,.6)",
  });
  const twoTone = words.map((w, i) => (
    <span key={i} style={{ color: i === words.length - 1 && words.length > 1 ? hi : "#fff" }}>
      {w}
      {i < words.length - 1 ? " " : ""}
    </span>
  ));
  const label = chip && chip !== "BERITA MU" ? chip : g.label;

  if (g.hook === "alert") {
    const blink = Math.floor(frame / 6) % 2 === 0;
    return (
      <div style={{ position: "absolute", top: 230, left: 0, right: 0, textAlign: "center", opacity: out }}>
        <div style={{ display: "inline-flex", alignItems: "center", gap: 14, background: g.p, color: "#fff", fontFamily: "Anton", fontSize: 64, padding: "6px 30px 10px", letterSpacing: 2 }}>
          <span style={{ width: 26, height: 26, borderRadius: 99, background: "#fff", opacity: blink ? 1 : 0.2 }} />
          {label}
        </div>
        <div style={{ ...big(120), marginTop: 22, padding: "0 60px", translate: `${frame < 8 ? (frame % 2 ? -14 : 14) : 0}px 0px` }}>{twoTone}</div>
      </div>
    );
  }
  if (g.hook === "scoreline") {
    return (
      <div style={{ position: "absolute", top: 210, left: 0, right: 0, opacity: out }}>
        <div style={{ margin: "0 auto", width: 820, background: "rgba(0,0,0,.75)", borderTop: `10px solid ${g.p}`, padding: "18px 30px 26px", textAlign: "center", translate: `0px ${interpolate(frame, [0, 9], [-300, 0], ease)}px` }}>
          <div style={{ fontFamily: "Inter", fontWeight: 900, fontSize: 30, color: g.p, letterSpacing: 6 }}>{label}</div>
          <div style={{ ...big(104), WebkitTextStroke: "0px", marginTop: 6 }}>{twoTone}</div>
        </div>
      </div>
    );
  }
  if (g.hook === "dossier") {
    return (
      <div style={{ position: "absolute", top: 240, left: 60, right: 60, opacity: out }}>
        <div style={{ fontFamily: "Inter", fontWeight: 900, fontSize: 30, color: g.p, letterSpacing: 8, opacity: interpolate(frame, [0, 6], [0, 1], clamp) }}>
          ■ {label}
        </div>
        <div style={{ height: 4, background: g.p, width: `${interpolate(frame, [2, 14], [0, 100], ease)}%`, margin: "12px 0 16px" }} />
        <div style={{ ...big(112), textAlign: "left", WebkitTextStroke: "0px", textShadow: "0 6px 20px rgba(0,0,0,.9)" }}>{twoTone}</div>
        <div
          style={{
            display: "inline-block", marginTop: 18, border: `5px solid ${g.p}`, color: g.p, fontFamily: "Anton", fontSize: 54, padding: "2px 22px",
            rotate: "-8deg", scale: interpolate(frame, [10, 16], [2.4, 1], { ...ease, output: "perceptual-scale" }), opacity: interpolate(frame, [10, 13], [0, 1], clamp),
          }}
        >
          UPDATE
        </div>
      </div>
    );
  }
  if (g.hook === "versus") {
    return (
      <div style={{ position: "absolute", top: 230, left: 0, right: 0, textAlign: "center", opacity: out }}>
        <div style={{ display: "inline-block", background: g.a, color: "#111", fontFamily: "Inter", fontWeight: 900, fontSize: 34, padding: "6px 20px", borderRadius: 99 }}>
          🔥 {label}
        </div>
        <div style={{ ...big(118), marginTop: 18, padding: "0 60px", scale: interpolate(frame, [0, 8], [0.4, 1], { ...ease, output: "perceptual-scale" }) }}>
          {twoTone}
        </div>
        <div style={{ fontFamily: "Anton", fontSize: 120, color: g.a, marginTop: 6, rotate: `${interpolate(frame, [6, 14], [-30, -6], ease)}deg`, opacity: interpolate(frame, [6, 10], [0, 1], clamp) }}>
          SETUJU?
        </div>
      </div>
    );
  }
  // banner (berita)
  return (
    <div style={{ position: "absolute", top: 190, left: 60, right: 60, textAlign: "center", opacity: out }}>
      <div
        style={{
          display: "inline-block", background: g.a, color: "#111", fontFamily: "Inter", fontWeight: 900, fontSize: 32, letterSpacing: 3,
          padding: "6px 18px", marginBottom: 14, transform: "skewX(-10deg)", scale: interpolate(frame, [0, 6], [0, 1], { ...clamp, easing: Easing.bezier(0.34, 1.56, 0.64, 1) }),
        }}
      >
        {label}
      </div>
      <div style={{ ...big(124), scale: interpolate(frame, [0, 7], [1.5, 1], ease) }}>{twoTone}</div>
    </div>
  );
};

const Ticker: React.FC<{ g: Gaya }> = ({ g }) => {
  const frame = useCurrentFrame();
  const txt = `${g.ticker} `.repeat(6);
  return (
    <div style={{ position: "absolute", left: 0, right: 0, bottom: 150, height: 62, background: g.id === "transfer" ? "#000" : g.p, borderTop: `3px solid ${g.id === "transfer" ? g.p : "#fff"}`, overflow: "hidden" }}>
      <div style={{ whiteSpace: "nowrap", fontFamily: "Inter", fontWeight: 900, fontSize: 32, lineHeight: "60px", color: g.id === "transfer" ? g.p : "#fff", translate: `${-(frame * 5) % 1400}px 0px` }}>
        {txt}
      </div>
    </div>
  );
};

// Bingkai tipis berwarna gaya (garis atas)
const Frame: React.FC<{ g: Gaya }> = ({ g }) => <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: 10, background: g.p }} />;

const EndCard: React.FC<{ g: Gaya; title: string; handle: string; poll?: { a: string; b: string } | null }> = ({ g, title, handle, poll }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = (d: number) => interpolate(frame, [d, d + 8], [0.6, 1], { ...clamp, easing: Easing.bezier(0.34, 1.56, 0.64, 1) });
  const fade = (d: number) => interpolate(frame, [d, d + 5], [0, 1], clamp);
  const stroke = { WebkitTextStroke: "9px #000", paintOrder: "stroke fill" } as const;
  const hi = g.a === "#FFFFFF" ? g.p : g.a;
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", top: poll ? 430 : 560, left: 70, right: 70, textAlign: "center", fontFamily: "Anton", fontSize: 104, lineHeight: 1.03, color: "#fff", ...stroke, scale: pop(0), opacity: fade(0) }}>
        {title.toUpperCase()}
      </div>
      {poll ? (
        <PollEnd a={poll.a} b={poll.b} g={g} />
      ) : (
        <div style={{ position: "absolute", top: 1020, width: "100%", textAlign: "center", opacity: fade(8) }}>
          <span style={{ background: g.p, color: g.id === "transfer" ? "#111" : "#fff", fontFamily: "Inter", fontWeight: 900, fontSize: 46, padding: "16px 34px", borderRadius: 999, whiteSpace: "nowrap", boxShadow: "0 10px 0 #000", display: "inline-block", scale: 1 + 0.05 * Math.sin((frame / fps) * Math.PI * 3) }}>
            💬 JAWAB DI KOMENTAR
          </span>
        </div>
      )}
      <div style={{ position: "absolute", top: poll ? 1260 : 1200, width: "100%", textAlign: "center", fontFamily: "Inter", fontWeight: 900, fontSize: 50, color: hi, ...stroke, opacity: fade(14) }}>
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

// Logo resmi United Go di pojok kiri atas setiap video
const Logo: React.FC = () => (
  <Img
    src={staticFile("logo.webp")}
    style={{ position: "absolute", top: 52, left: 40, width: 150, height: 160, objectFit: "contain", filter: "drop-shadow(0 6px 14px rgba(0,0,0,.6))" }}
  />
);
