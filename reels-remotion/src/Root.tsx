import React from "react";
import { CalculateMetadataFunction, Composition } from "remotion";
import { News } from "./News";
import { Reel } from "./Reel";
import { ReelProps } from "./types";

const FPS = 30;

const calculateMetadata: CalculateMetadataFunction<ReelProps> = ({ props }) => {
  return {
    durationInFrames: Math.max(30, Math.ceil((props.totalMs / 1000) * FPS)),
    defaultOutName: "reels",
  };
};

// Contoh props untuk pratinjau di Remotion Studio. Saat bekerja, Reza mengirim props asli lewat --props.
const demo: ReelProps = {
  handle: "@unitedgo.id",
  chip: "KABAR MU",
  musicVolume: 0.12,
  totalMs: 9000,
  audio: null,
  music: null,
  scenes: [
    { kind: "hook", title: "MU bikin kejutan besar", startMs: 0, durMs: 3000, media: { type: "design" } },
    { kind: "body", title: "Fakta pertama yang bikin heboh", startMs: 3000, durMs: 3000, media: { type: "design" }, n: 1,
      card: { type: "skor", label: "FULL-TIME", home: { short: "CHE", name: "Chelsea", score: 2 }, away: { short: "MUN", name: "Man Utd", score: 0 } } },
    { kind: "end", title: "Setuju gak, Reds?", startMs: 6000, durMs: 3000, media: { type: "design" } },
  ],
  captions: [
    { text: "Kabar", startMs: 100, endMs: 600, timestampMs: 350, confidence: 1 },
    { text: " besar", startMs: 600, endMs: 1100, timestampMs: 850, confidence: 1 },
    { text: " dari", startMs: 1100, endMs: 1500, timestampMs: 1300, confidence: 1 },
    { text: " Old", startMs: 1500, endMs: 1900, timestampMs: 1700, confidence: 1 },
    { text: " Trafford!", startMs: 1900, endMs: 2600, timestampMs: 2250, confidence: 1 },
  ],
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
    <Composition
      id="UnitedGoReel"
      component={News}
      durationInFrames={270}
      fps={FPS}
      width={1080}
      height={1920}
      defaultProps={demo}
      calculateMetadata={calculateMetadata}
    />
    <Composition
      id="UnitedGoReelKlasik"
      component={Reel}
      durationInFrames={270}
      fps={FPS}
      width={1080}
      height={1920}
      defaultProps={demo}
      calculateMetadata={calculateMetadata}
    />
    </>
  );
};
