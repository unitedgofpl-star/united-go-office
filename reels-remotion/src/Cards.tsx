import React from "react";
import { Easing, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { Card, RED, Team, YELLOW } from "./types";

const ease = { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.16, 1, 0.3, 1) } as const;

const Crest: React.FC<{ t: Team; size: number }> = ({ t, size }) =>
  t.crest ? (
    <Img src={staticFile(t.crest)} style={{ width: size, height: size, objectFit: "contain", filter: "drop-shadow(0 4px 8px rgba(0,0,0,.5))" }} />
  ) : (
    <div style={{ width: size, height: size, borderRadius: size, background: "#fff", color: "#111", display: "grid", placeItems: "center", fontFamily: "Anton", fontSize: size * 0.32 }}>
      {t.short}
    </div>
  );

// Kartu FULL-TIME besar di bagian atas (seperti grafis kanal berita bola)
export const ScoreCard: React.FC<{ card: Extract<Card, { type: "skor" }> }> = ({ card }) => {
  const frame = useCurrentFrame();
  const y = interpolate(frame, [0, 9], [-640, 0], ease);
  const pop = interpolate(frame, [6, 14], [0.6, 1], { ...ease, output: "perceptual-scale" });
  return (
    <div style={{ position: "absolute", left: 0, right: 0, top: 0, height: 640, translate: `0px ${y}px` }}>
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: `linear-gradient(180deg, ${RED} 0%, #b01218 100%)`,
          clipPath: "polygon(0 0, 100% 0, 100% 86%, 0 100%)",
          boxShadow: "0 20px 40px rgba(0,0,0,.4)",
        }}
      />
      <div style={{ position: "absolute", top: 150, left: 0, right: 0, display: "flex", justifyContent: "center", alignItems: "center", gap: 46 }}>
        <Crest t={card.home} size={150} />
        <div style={{ fontFamily: "Anton", fontSize: 190, color: "#fff", lineHeight: 1, letterSpacing: 4, scale: pop, textShadow: "0 8px 0 rgba(0,0,0,.25)" }}>
          {card.home.score ?? "-"}-{card.away.score ?? "-"}
        </div>
        <Crest t={card.away} size={150} />
      </div>
      <div
        style={{
          position: "absolute",
          top: 360,
          left: 0,
          right: 0,
          textAlign: "center",
          fontFamily: "Anton",
          fontStyle: "italic",
          fontSize: 150,
          color: "#fff",
          lineHeight: 1,
          transform: "skewX(-8deg)",
          textShadow: "0 8px 0 rgba(0,0,0,.25)",
        }}
      >
        {card.label}
      </div>
      {card.info ? (
        <div style={{ position: "absolute", top: 90, left: 0, right: 0, textAlign: "center", fontFamily: "Inter", fontWeight: 800, fontSize: 30, color: YELLOW, letterSpacing: 3 }}>
          {card.info}
        </div>
      ) : null}
    </div>
  );
};

const RES_BG = { W: "#1E9E4A", D: "#6B7280", L: RED } as const;

// Daftar hasil laga terakhir di sisi kanan
export const FormCard: React.FC<{ card: Extract<Card, { type: "form" }> }> = ({ card }) => {
  const frame = useCurrentFrame();
  return (
    <div style={{ position: "absolute", right: 34, top: 250, width: 330 }}>
      <div
        style={{
          fontFamily: "Anton",
          fontSize: 44,
          color: "#111",
          background: YELLOW,
          padding: "4px 16px 8px",
          marginBottom: 14,
          transform: "skewX(-8deg)",
          opacity: interpolate(frame, [0, 5], [0, 1], ease),
        }}
      >
        {card.title}
      </div>
      {card.rows.map((r, i) => {
        const d = 4 + i * 4;
        return (
          <div
            key={i}
            style={{
              display: "flex",
              alignItems: "center",
              gap: 10,
              background: "rgba(255,255,255,0.94)",
              borderRadius: 14,
              padding: "10px 12px",
              marginBottom: 12,
              boxShadow: "0 8px 20px rgba(0,0,0,.35)",
              translate: `${interpolate(frame, [d, d + 8], [420, 0], ease)}px 0px`,
            }}
          >
            <Crest t={r.home} size={62} />
            <div
              style={{
                flex: 1,
                textAlign: "center",
                background: RES_BG[r.res],
                color: "#fff",
                fontFamily: "Anton",
                fontSize: 46,
                borderRadius: 10,
                padding: "0 6px 4px",
              }}
            >
              {r.home.score}-{r.away.score}
            </div>
            <Crest t={r.away} size={62} />
          </div>
        );
      })}
    </div>
  );
};
