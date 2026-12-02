import { useRef } from "react";
export type Quad = [number, number][];
export const defaultQuad: Quad = [
  [0, 0],
  [1, 0],
  [1, 1],
  [0, 1],
];
const labels = ["Haut gauche", "Haut droit", "Bas droit", "Bas gauche"];
export function PerspectiveOverlay({
  corners,
  onChange,
}: {
  corners: Quad;
  onChange: (q: Quad) => void;
}) {
  const active = useRef<number | null>(null);
  function update(index: number, x: number, y: number) {
    onChange(
      corners.map((point, i) =>
        i === index
          ? [Math.max(0, Math.min(1, x)), Math.max(0, Math.min(1, y))]
          : point,
      ),
    );
  }
  return (
    <svg
      className="perspective-overlay"
      viewBox="0 0 1000 1000"
      preserveAspectRatio="none"
      aria-label="Cadre de correction de perspective"
      onPointerMove={(e) => {
        if (active.current === null) return;
        const rect = e.currentTarget.getBoundingClientRect();
        update(
          active.current,
          (e.clientX - rect.left) / rect.width,
          (e.clientY - rect.top) / rect.height,
        );
      }}
      onPointerUp={() => {
        active.current = null;
      }}
      onPointerCancel={() => {
        active.current = null;
      }}
    >
      <polygon
        points={corners.map(([x, y]) => `${x * 1000},${y * 1000}`).join(" ")}
        fill="#b8593610"
        stroke="#b85936"
        strokeWidth="2"
        vectorEffect="non-scaling-stroke"
      />
      {corners.map(([x, y], i) => (
        <circle
          key={i}
          cx={x * 1000}
          cy={y * 1000}
          r="18"
          fill="#b85936"
          stroke="white"
          strokeWidth="2"
          vectorEffect="non-scaling-stroke"
          tabIndex={0}
          role="button"
          aria-label={`Coin ${labels[i]}, flèches pour déplacer`}
          onPointerDown={(e) => {
            e.preventDefault();
            active.current = i;
            e.currentTarget.ownerSVGElement?.setPointerCapture(e.pointerId);
          }}
          onKeyDown={(e) => {
            const directions: Record<string, [number, number]> = {
              ArrowLeft: [-0.01, 0],
              ArrowRight: [0.01, 0],
              ArrowUp: [0, -0.01],
              ArrowDown: [0, 0.01],
            };
            const delta = directions[e.key];
            if (delta) {
              e.preventDefault();
              update(i, x + delta[0], y + delta[1]);
            }
          }}
        />
      ))}
    </svg>
  );
}
