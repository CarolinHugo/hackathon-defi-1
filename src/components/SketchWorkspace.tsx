import { useState } from "react";
import type { CSSProperties } from "react";
import { ArrowRight, Crop, ImageUp, ScanLine } from "lucide-react";
import type { Asset, Project } from "../lib/api";

interface Props {
  project: Project;
  busy: boolean;
  onImport: () => void;
  onContinue: () => void;
  onDrop: (file: File) => void;
  onCrop: (crop: {
    x: number;
    y: number;
    width: number;
    height: number;
  }) => void;
}

export function SketchWorkspace({
  project,
  busy,
  onImport,
  onContinue,
  onDrop,
  onCrop,
}: Props) {
  const original = project.original;
  const [dragging, setDragging] = useState(false);
  const [showCrop, setShowCrop] = useState(false);
  const [rect, setRect] = useState({ x: 0, y: 0, width: 100, height: 100 });
  const preview: Asset | null = showCrop ? original : project.sketch;
  const crop = original
    ? {
        x: Math.round((rect.x / 100) * original.width),
        y: Math.round((rect.y / 100) * original.height),
        width: Math.min(
          original.width - Math.round((rect.x / 100) * original.width),
          Math.round((rect.width / 100) * original.width),
        ),
        height: Math.min(
          original.height - Math.round((rect.y / 100) * original.height),
          Math.round((rect.height / 100) * original.height),
        ),
      }
    : null;

  return (
    <div className="workbench">
      <section
        className={`canvas-panel sketch-panel ${dragging ? "is-dragging" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          if (e.dataTransfer.files[0]) onDrop(e.dataTransfer.files[0]);
        }}
      >
        <div className="canvas-toolbar sketch-toolbar">
          <span className="flex items-center gap-2">
            <ScanLine size={17} />
            {showCrop ? "Choisir la vue de départ" : "Croquis du projet"}
          </span>
          <button
            className="icon-button"
            onClick={onImport}
            aria-label="Importer un nouveau croquis"
          >
            <ImageUp size={19} />
          </button>
        </div>
        <figure className="sketch-canvas">
          {preview ? (
            <div
              className="crop-image-wrap"
              style={
                {
                  "--crop-aspect": preview.width / preview.height,
                } as CSSProperties
              }
            >
              <img src={preview.url} alt="Croquis du projet" />
              {showCrop && (
                <div
                  className="crop-box"
                  style={{
                    left: `${rect.x}%`,
                    top: `${rect.y}%`,
                    width: `${rect.width}%`,
                    height: `${rect.height}%`,
                  }}
                />
              )}
            </div>
          ) : (
            <div className="empty-canvas">
              <ImageUp size={40} />
              <p>Déposez un croquis pour commencer</p>
              <button className="button button-outline" onClick={onImport}>
                Choisir une image
              </button>
            </div>
          )}
          <figcaption>{preview?.name ?? "JPG, PNG ou WebP"}</figcaption>
          {dragging && (
            <div className="drop-overlay">
              <ImageUp size={32} />
              Déposez votre croquis ici
            </div>
          )}
        </figure>
      </section>
      <aside className="inspector">
        <h2>Votre point de départ</h2>
        <p className="body-note">
          Isolez une seule vue de la chaise. Le cadrage sera utilisé pour guider
          le rendu et conserver ses proportions.
        </p>
        <button
          className="button button-outline w-full"
          onClick={onImport}
          disabled={busy}
        >
          <ImageUp size={17} />
          Importer un croquis
        </button>
        {original && (
          <section className="crop-controls">
            <button
              className="text-button"
              onClick={() => setShowCrop(!showCrop)}
            >
              <Crop size={17} />
              {showCrop ? "Voir le croquis retenu" : "Recadrer une vue"}
            </button>
            {showCrop && (
              <>
                <div className="crop-presets">
                  <button
                    onClick={() =>
                      setRect({ x: 0, y: 0, width: 100, height: 100 })
                    }
                  >
                    Image entière
                  </button>
                  <button
                    onClick={() =>
                      setRect({ x: 0, y: 0, width: 50, height: 100 })
                    }
                  >
                    Moitié gauche
                  </button>
                  <button
                    onClick={() =>
                      setRect({ x: 50, y: 0, width: 50, height: 100 })
                    }
                  >
                    Moitié droite
                  </button>
                </div>
                {(
                  [
                    ["x", "Position horizontale"],
                    ["y", "Position verticale"],
                    ["width", "Largeur du cadre"],
                    ["height", "Hauteur du cadre"],
                  ] as const
                ).map(([key, label]) => (
                  <label className="range-field" key={key}>
                    <span>
                      {label} <small>{rect[key]} %</small>
                    </span>
                    <input
                      type="range"
                      min={key === "width" || key === "height" ? 5 : 0}
                      max={
                        key === "x"
                          ? 100 - rect.width
                          : key === "y"
                            ? 100 - rect.height
                            : key === "width"
                              ? 100 - rect.x
                              : 100 - rect.y
                      }
                      value={rect[key]}
                      onChange={(e) =>
                        setRect({ ...rect, [key]: Number(e.target.value) })
                      }
                    />
                  </label>
                ))}
                <p className="body-note">
                  {crop?.width} × {crop?.height} px · original conservé
                </p>
                <button
                  className="button button-outline w-full"
                  disabled={busy || !crop?.width || !crop?.height}
                  onClick={() => {
                    if (crop) {
                      onCrop(crop);
                      setShowCrop(false);
                    }
                  }}
                >
                  Enregistrer le cadrage
                </button>
              </>
            )}
          </section>
        )}
        <div className="inspector-actions">
          <button
            className="button button-primary w-full"
            onClick={onContinue}
            disabled={!project.sketch || busy}
          >
            Passer aux rendus
            <ArrowRight size={19} />
          </button>
        </div>
      </aside>
    </div>
  );
}
