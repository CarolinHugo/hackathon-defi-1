import type { Asset, TraceSet } from "../lib/api";
export function TracePreview({
  source,
  traces,
  proposed,
}: {
  source: Asset;
  traces: TraceSet;
  proposed?: TraceSet;
}) {
  const outlines = ["back_outline", "seat_outline", "hole_outline"] as const;
  function points(values: [number, number][], closed = false) {
    return [...values, ...(closed && values.length ? [values[0]] : [])]
      .map(([x, y]) => `${x * 1000},${y * 1000}`)
      .join(" ");
  }
  return (
    <figure className="trace-preview">
      <div
        className="trace-image"
        style={{
          aspectRatio: source.width / source.height,
          maxWidth: (430 * source.width) / source.height,
          width: "100%",
        }}
      >
        <img
          src={source.url}
          alt="Croquis de référence et contours de la reconstruction"
        />
        <svg
          className="trace-overlay"
          viewBox="0 0 1000 1000"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          {outlines.map((key) => (
            <polyline
              key={key}
              points={points(traces[key] ?? [], true)}
              stroke="#a65b38"
              strokeWidth="1.5"
              fill="none"
              vectorEffect="non-scaling-stroke"
            />
          ))}
          <polyline
            points={points(traces.frame_path ?? [])}
            stroke="#387e79"
            strokeWidth="2"
            fill="none"
            vectorEffect="non-scaling-stroke"
          />
          {proposed && (
            <polyline
              points={points(proposed.frame_path ?? [])}
              stroke="#826bb5"
              strokeWidth="2.5"
              strokeDasharray="5 3"
              fill="none"
              vectorEffect="non-scaling-stroke"
            />
          )}
        </svg>
      </div>
      <figcaption>
        {proposed
          ? "Vert : appuis actuels · Violet : ajustement proposé"
          : "Contours de coque et chemin du piètement à comparer au dessin."}
      </figcaption>
    </figure>
  );
}
