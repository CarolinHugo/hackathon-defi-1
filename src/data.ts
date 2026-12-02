export type Stage = "sketch" | "renders" | "fabrication" | "summary";
export type ViewMode = "studio" | "lifestyle";
export type FinishId = "natural" | "blue" | "clay";

export interface Finish {
  id: FinishId;
  name: string;
  color: string;
  image: string;
  description: string;
}

export interface Sketch {
  url: string;
  name: string;
  file?: File;
}

export interface Dimensions {
  height: string;
  width: string;
  depth: string;
  thickness: string;
  seatHeight?: string;
  railWidth?: string;
  stockWidth?: string;
  stockHeight?: string;
  toolDiameter?: string;
  screwDiameter?: string;
  clearance?: string;
  assembly?: "screws" | "manual" | "";
}

export const finishes: Finish[] = [
  {
    id: "natural",
    name: "Jaune paille",
    color: "#e8d5a5",
    image: "/assets/atto-natural.webp",
    description: "Finition claire",
  },
  {
    id: "blue",
    name: "Bleu ardoise",
    color: "#91a5b8",
    image: "/assets/atto-blue.png",
    description: "Finition colorée",
  },
  {
    id: "clay",
    name: "Rouge argile",
    color: "#a34d37",
    image: "/assets/atto-clay.webp",
    description: "Finition colorée",
  },
];

export const originalSketch: Sketch = {
  url: "/assets/atto-sketch.jpg",
  name: "sktech_chaise_atto.jpg",
};

export const initialIntention =
  "Une assise légère, une coque continue et des courbes douces.";

export function hasCompleteDimensions(dimensions: Dimensions) {
  return Object.values(dimensions).every(
    (value) =>
      value !== undefined &&
      value.trim() !== "" &&
      Number.isFinite(Number(value)) &&
      Number(value) > 0,
  );
}
