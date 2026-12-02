import { useState } from "react";
import { Check, LoaderCircle, Sparkles } from "lucide-react";
import { PerspectiveOverlay, defaultQuad } from "./PerspectiveOverlay";
import type { Quad } from "./PerspectiveOverlay";
import type { CSSProperties } from "react";
import { ArrowRight, Crop, ImageUp, ScanLine } from "lucide-react";
import type { Asset, Project } from "../lib/api";

interface Props {
  project: Project;
  busy: boolean;
  onImport: () => void;
  onContinue: () => void;
  onDrop: (file: File) => void;
  onRectify: (corners: Quad) => void;
  onGenerate: () => void;
  onIntentionChange: (value: string) => void;
  onValidateDrawing: (jobId: string, assetId: string) => void;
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
  onRectify,
  onGenerate,
  onIntentionChange,
  onValidateDrawing,
}: Props) {
  const original = project.original;
  const [dragging, setDragging] = useState(false);
  const [showCrop, setShowCrop] = useState(false);
  const [rect, setRect] = useState({ x: 0, y: 0, width: 100, height: 100 });
  const [perspective, setPerspective] = useState(false);
  const [corners, setCorners] = useState<Quad>(
    project.correction?.corners ?? defaultQuad,
  );
  const [selected, setSelected] = useState<Asset | null>(
    project.clean_validation?.asset ?? null,
  );
  const jobs = project.jobs ?? [];
  const cleanJob = jobs.find(
    (job) =>
      job.kind === "clean" &&
      job.sketch.id === (project.corrected ?? project.sketch)?.id &&
      job.drawing_intention === project.drawing_intention &&
      job.variants?.length &&
      (job.status === "succeeded" || job.status === "running"),
  );
  const active = jobs.find(
    (job) => job.status === "running" || job.status === "queued",
  );
  const error = jobs[0]?.status === "failed" ? jobs[0] : null;
  const variants = cleanJob?.variants ?? [];
  const preview: Asset | null = showCrop
    ? original
    : perspective
      ? project.sketch
      : (selected ??
        project.clean_validation?.asset ??
        project.corrected ??
        project.sketch);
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
      <div className="preview-column">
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
              {showCrop
                ? "Choisir la vue de départ"
                : perspective
                  ? "Ajuster les quatre coins"
                  : "Croquis du projet"}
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
                {perspective && !showCrop && (
                  <PerspectiveOverlay corners={corners} onChange={setCorners} />
                )}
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
        {active && (
          <div className="job-status" role="status">
            <LoaderCircle className="spin" size={18} />
            <span>{active.phase}</span>
          </div>
        )}
        {error && (
          <div className="job-error" role="alert">
            {error.error}
          </div>
        )}
        {variants.length > 0 && (
          <section className="drawing-variants">
            <h2>Propositions de croquis</h2>
            <div className="variant-list">
              {variants.map((variant) => (
                <button
                  key={variant.asset.id}
                  className="variant-button"
                  aria-pressed={preview?.id === variant.asset.id}
                  onClick={() => {
                    setSelected(variant.asset);
                    setShowCrop(false);
                    setPerspective(false);
                  }}
                >
                  <span className="variant-image">
                    <img src={variant.asset.url} alt="" />
                  </span>
                  <span>{variant.name}</span>
                </button>
              ))}
            </div>
          </section>
        )}
      </div>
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
              onClick={() => {
                setShowCrop(!showCrop);
                setPerspective(false);
                setSelected(null);
              }}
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
        {project.sketch && (
          <section className="drawing-preparation">
            <button
              className="text-button"
              onClick={() => {
                setPerspective(!perspective);
                setShowCrop(false);
                setSelected(null);
              }}
            >
              Corriger la perspective
            </button>
            {perspective && (
              <>
                <p className="body-note">
                  Déplacez les coins pour redresser le plan du dessin
                  photographié. Contrôlez ensuite les proportions de la chaise.
                </p>
                <details>
                  <summary>Coordonnées des coins</summary>
                  {corners.map(([x, y], i) => (
                    <div className="corner-inputs" key={i}>
                      <span>
                        {
                          [
                            "Haut gauche",
                            "Haut droit",
                            "Bas droit",
                            "Bas gauche",
                          ][i]
                        }
                      </span>
                      {([0, 1] as const).map((axis) => (
                        <input
                          key={axis}
                          aria-label={`${["Haut gauche", "Haut droit", "Bas droit", "Bas gauche"][i]} ${axis === 0 ? "horizontal" : "vertical"} en pour cent`}
                          type="number"
                          min="0"
                          max="100"
                          value={Math.round((axis === 0 ? x : y) * 100)}
                          onChange={(e) =>
                            setCorners(
                              corners.map((point, index) =>
                                index === i
                                  ? axis === 0
                                    ? [Number(e.target.value) / 100, point[1]]
                                    : [point[0], Number(e.target.value) / 100]
                                  : point,
                              ),
                            )
                          }
                        />
                      ))}
                    </div>
                  ))}
                </details>
                <button
                  className="text-button"
                  onClick={() => setCorners(defaultQuad)}
                >
                  Réinitialiser les coins
                </button>
                <button
                  className="button button-outline w-full"
                  disabled={busy || Boolean(active)}
                  onClick={() => {
                    onRectify(corners);
                    setPerspective(false);
                    setSelected(null);
                  }}
                >
                  Appliquer la correction
                </button>
              </>
            )}
            <div className="drawing-comparison">
              <button
                onClick={() => {
                  setSelected(project.sketch);
                  setShowCrop(false);
                  setPerspective(false);
                }}
              >
                Croquis de départ
              </button>
              {project.corrected && (
                <button
                  onClick={() => {
                    setSelected(project.corrected!);
                    setShowCrop(false);
                    setPerspective(false);
                  }}
                >
                  Perspective corrigée
                </button>
              )}
            </div>
            <label className="section-label" htmlFor="drawing-intention">
              Intention du croquis propre
            </label>
            <textarea
              id="drawing-intention"
              rows={3}
              maxLength={2000}
              value={project.drawing_intention ?? ""}
              onChange={(e) => onIntentionChange(e.target.value)}
            />
            <button
              className="button button-primary w-full"
              disabled={busy || Boolean(active)}
              onClick={onGenerate}
            >
              <Sparkles size={16} />
              Proposer trois croquis propres
            </button>
            {selected && variants.some((v) => v.asset.id === selected.id) && (
              <button
                className="button button-outline w-full"
                disabled={busy || cleanJob?.status !== "succeeded"}
                onClick={() => onValidateDrawing(cleanJob!.id, selected.id)}
              >
                Valider ce croquis propre
                <Check size={16} />
              </button>
            )}
            {project.clean_validation && (
              <p className="validation-status">
                <Check size={16} />
                Croquis propre retenu
              </p>
            )}
          </section>
        )}
        <div className="inspector-actions">
          <button
            className="button button-primary w-full"
            onClick={onContinue}
            disabled={!project.clean_validation || busy}
          >
            Passer aux rendus
            <ArrowRight size={19} />
          </button>
        </div>
      </aside>
    </div>
  );
}
