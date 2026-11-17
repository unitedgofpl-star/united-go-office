import type { Caption } from "@remotion/captions";

export type Media = {
  type: "photo" | "clip" | "design";
  src?: string; // path di dalam public/, mis. "job/m1.jpg"
  x?: number; // titik wajah, persen dari kiri
  y?: number; // titik wajah, persen dari atas
  w?: number;
  h?: number;
};

export type Scene = {
  kind: "hook" | "body" | "end";
  title: string;
  startMs: number;
  durMs: number;
  media: Media;
  credit?: string;
  n?: number; // nomor adegan isi
};

export type ReelProps = {
  handle: string;
  chip: string;
  scenes: Scene[];
  captions: Caption[];
  audio?: string | null;
  music?: string | null;
  musicVolume: number;
  totalMs: number;
};

export const RED = "#DA291C";
export const YELLOW = "#FFE500";
export const INK = "#0B0B0F";
