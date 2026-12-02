import { useRef, useState } from "react";
import type { Asset, TraceGroup, TraceSet } from "../lib/api";
export const traceGroups: {
  key: TraceGroup;
  label: string;
  minimum: number;
  description: string;
  color: string;
}[] = [
  {
    key: "back_quad",
    label: "Plan du dossier",
    minimum: 4,
    description:
      "Quatre coins virtuels du dossier, haut gauche, haut droit, bas droit, bas gauche.",
    color: "#97753b",
  },
  {
    key: "back_outline",
    label: "Contour du dossier",
    minimum: 6,
    description: "Suivez le bord extérieur du dossier, autour de ses arrondis.",
    color: "#b85936",
  },
  {
    key: "hole_outline",
    label: "Ouverture",
    minimum: 0,
    description:
      "Suivez le bord de l’ouverture. Laissez vide si le dossier n’en a pas.",
    color: "#367b94",
  },
  {
    key: "seat_quad",
    label: "Plan de l’assise",
    minimum: 4,
    description:
      "Avant gauche, avant droit, arrière droit, arrière gauche du plan d’assise.",
    color: "#826bb5",
  },
  {
    key: "seat_outline",
    label: "Contour de l’assise",
    minimum: 6,
    description:
      "Suivez le contour de l’assise, dans le même ordre que son plan.",
    color: "#567e41",
  },
  {
    key: "frame_quad",
    label: "Plan du piètement",
    minimum: 4,
    description:
      "Sur le flanc visible, sommet du pied avant, sommet du pied arrière, sol du pied arrière, sol du pied avant.",
    color: "#b05f8c",
  },
  {
    key: "shell_profile",
    label: "Profil de coque",
    minimum: 4,
    description:
      "Du bord avant de l’assise au sommet du dossier, sur le même côté que le piètement.",
    color: "#bd8a2c",
  },
  {
    key: "frame_path",
    label: "Chemin du flanc",
    minimum: 4,
    description:
      "Sol du pied avant, coude avant, sous l’assise, coude arrière, sol du pied arrière.",
    color: "#387e79",
  },
];
export const emptyTraces = (): TraceSet => ({ back_quad: [], back_outline: [], hole_outline: [], seat_quad: [], seat_outline: [], frame_quad: [], shell_profile: [], frame_path: [] });

export function TraceEditor({
  source,
  traces,
  onChange,
  disabled,
}: {
  source: Asset;
  traces: TraceSet;
  onChange: (t: TraceSet) => void;
  disabled: boolean;
}) {
  const [group, setGroup] = useState<TraceGroup>("back_outline");
  const [selected, setSelected] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);
  const [zoom, setZoom] = useState(false);
  const dragging = useRef<number | null>(null);
  const info = traceGroups.find((g) => g.key === group)!;
  const points = traces[group] ?? [];
  function update(index: number, x: number, y: number) {
    onChange({
      ...traces,
      [group]: points.map((p, i) =>
        i === index
          ? [Math.max(0, Math.min(1, x)), Math.max(0, Math.min(1, y))]
          : p,
      ),
    });
  }
  return (
    <section className="trace-editor">
      <div className="trace-groups">
        {traceGroups.map((g) => (
          <button
            key={g.key}
            aria-pressed={group === g.key}
            onClick={() => {
              setGroup(g.key);
              setSelected(null);
              setAdding(false);
            }}
          >
            {g.label}
            <small>{traces[g.key]?.length ?? 0}</small>
          </button>
        ))}
      </div>
      <p className="body-note trace-instruction">{info.description}</p>
      <div className="trace-canvas">
        <div
          className="trace-image"
          style={{
            width: zoom ? "165%" : "100%",
            aspectRatio: source.width / source.height,
          }}
        >
          <img
            src={source.url}
            alt="Croquis propre de référence avec les tracés superposés"
          />
          <svg
            viewBox="0 0 1000 1000"
            preserveAspectRatio="none"
            className="trace-overlay"
            onPointerDown={(e) => {
              if (
                !adding ||
                disabled ||
                (group.endsWith("_quad") && points.length >= 4)
              )
                return;
              const rect = e.currentTarget.getBoundingClientRect();
              onChange({
                ...traces,
                [group]: [
                  ...points,
                  [
                    (e.clientX - rect.left) / rect.width,
                    (e.clientY - rect.top) / rect.height,
                  ],
                ],
              });
            }}
            onPointerMove={(e) => {
              if (dragging.current === null || disabled) return;
              const rect = e.currentTarget.getBoundingClientRect();
              update(
                dragging.current,
                (e.clientX - rect.left) / rect.width,
                (e.clientY - rect.top) / rect.height,
              );
            }}
            onPointerUp={() => {
              dragging.current = null;
            }}
            onPointerCancel={() => {
              dragging.current = null;
            }}
          >
            {traceGroups.map((g) => {
              const pts = traces[g.key] ?? [];
              if (!pts.length) return null;
              const closed =
                g.key.endsWith("_quad") || g.key.endsWith("_outline");
              return (
                <polyline
                  key={g.key}
                  points={[...pts, ...(closed ? [pts[0]] : [])]
                    .map(([x, y]) => `${x * 1000},${y * 1000}`)
                    .join(" ")}
                  fill="none"
                  stroke={g.color}
                  strokeWidth={group === g.key ? 2 : 1}
                  opacity={group === g.key ? 1 : 0.35}
                  strokeDasharray={g.key.endsWith("_quad") ? "6 4" : undefined}
                  vectorEffect="non-scaling-stroke"
                />
              );
            })}
            {points.map(([x, y], i) => (
              <circle
                key={i}
                cx={x * 1000}
                cy={y * 1000}
                r={selected === i ? 11 : 8}
                fill={info.color}
                stroke="white"
                strokeWidth="1.5"
                vectorEffect="non-scaling-stroke"
                tabIndex={0}
                role="button"
                aria-label={`${info.label}, point ${i + 1}, flèches pour déplacer`}
                onPointerDown={(e) => {
                  e.stopPropagation();
                  if (disabled) return;
                  setSelected(i);
                  dragging.current = i;
                  e.currentTarget.ownerSVGElement?.setPointerCapture(
                    e.pointerId,
                  );
                }}
                onKeyDown={(e) => {
                  if (disabled) return;
                  const delta: Record<string, [number, number]> = {
                    ArrowLeft: [-0.005, 0],
                    ArrowRight: [0.005, 0],
                    ArrowUp: [0, -0.005],
                    ArrowDown: [0, 0.005],
                  };
                  if (delta[e.key]) {
                    e.preventDefault();
                    update(i, x + delta[e.key][0], y + delta[e.key][1]);
                  }
                }}
              />
            ))}
          </svg>
        </div>
      </div>
      <div className="trace-actions">
        <button
          className="text-button"
          aria-pressed={adding}
          disabled={disabled || (group.endsWith("_quad") && points.length >= 4)}
          onClick={() => setAdding(!adding)}
        >
          {adding ? "Terminer l’ajout" : "Ajouter des points"}
        </button>
        <button
          className="text-button"
          disabled={disabled || selected === null}
          onClick={() => {
            onChange({
              ...traces,
              [group]: points.filter((_, i) => i !== selected),
            });
            setSelected(null);
          }}
        >
          Supprimer le point
        </button>
        <button className="text-button" onClick={() => setZoom(!zoom)}>
          {zoom ? "Vue entière" : "Agrandir le tracé"}
        </button>
      </div>
      {selected !== null && points[selected] && (
        <div className="trace-point-fields">
          <span>Point {selected + 1}</span>
          {([0, 1] as const).map((axis) => (
            <label key={axis}>
              {axis === 0 ? "X" : "Y"}
              <input
                aria-label={`${info.label} point ${selected + 1} ${axis === 0 ? "horizontal" : "vertical"} en pour cent`}
                type="number"
                min="0"
                max="100"
                step=".1"
                disabled={disabled}
                value={Number((points[selected][axis] * 100).toFixed(1))}
                onChange={(e) =>
                  update(
                    selected,
                    axis === 0
                      ? Number(e.target.value) / 100
                      : points[selected][0],
                    axis === 1
                      ? Number(e.target.value) / 100
                      : points[selected][1],
                  )
                }
              />
              <span>%</span>
            </label>
          ))}
        </div>
      )}
    </section>
  );
}
