import { useState } from "react";
import { ArrowRight, Check, ZoomIn, ZoomOut } from "lucide-react";
import { finishes } from "../data";
import type { Finish, FinishId, ViewMode } from "../data";

interface RenderWorkspaceProps {
  finish: Finish;
  intention: string;
  view: ViewMode;
  validated: boolean;
  onFinishChange: (id: FinishId) => void;
  onIntentionChange: (value: string) => void;
  onViewChange: (view: ViewMode) => void;
  onValidate: () => void;
  onContinue: () => void;
  onShowSketch: () => void;
}

export function RenderWorkspace({
  finish,
  intention,
  view,
  validated,
  onFinishChange,
  onIntentionChange,
  onViewChange,
  onValidate,
  onContinue,
  onShowSketch,
}: RenderWorkspaceProps) {
  const [zoom, setZoom] = useState(1);

  function changeView(nextView: ViewMode) {
    setZoom(1);
    onViewChange(nextView);
  }

  return (
    <div className="workbench">
      <div className="preview-column">
        <section className="canvas-panel" aria-label="Aperçu du rendu">
          <div className="canvas-toolbar">
            <div className="view-switch" aria-label="Présentation du meuble">
              <button
                aria-pressed={view === "studio"}
                onClick={() => changeView("studio")}
              >
                Studio
              </button>
              <button
                aria-pressed={view === "lifestyle"}
                onClick={() => changeView("lifestyle")}
              >
                En situation
              </button>
            </div>
            <div className="zoom-controls">
              <button
                className="icon-button"
                aria-label="Réduire le rendu"
                disabled={zoom <= 0.8}
                onClick={() => setZoom((value) => Math.max(0.8, value - 0.1))}
              >
                <ZoomOut size={18} strokeWidth={1.6} />
              </button>
              <span className="zoom-divider" />
              <button
                className="icon-button"
                aria-label="Agrandir le rendu"
                disabled={zoom >= 1.4}
                onClick={() => setZoom((value) => Math.min(1.4, value + 0.1))}
              >
                <ZoomIn size={18} strokeWidth={1.6} />
              </button>
            </div>
          </div>

          <figure
            className={`render-canvas ${view === "lifestyle" ? "is-lifestyle" : ""}`}
          >
            <div className="image-stage">
              {view === "studio" && (
                <div className="ground-shadow" aria-hidden="true" />
              )}
              <img
                key={`${finish.id}-${view}`}
                className={view === "studio" ? "product-photo" : "scene-photo"}
                src={
                  view === "studio"
                    ? finish.image
                    : "/assets/atto-lifestyle.jpg"
                }
                alt={
                  view === "studio"
                    ? `Chaise Atto, finition ${finish.name.toLowerCase()}`
                    : "La collection Atto dans un intérieur aux murs en pierre claire"
                }
                style={{ transform: `scale(${zoom})` }}
              />
            </div>
            <figcaption className="canvas-caption">
              <span>
                {view === "studio" ? finish.name : "La collection Atto"}
              </span>
              <span className="reference-credit">
                Référence designer · Anthony
              </span>
            </figcaption>
          </figure>
        </section>

        <section className="variants" aria-label="Variantes de finition">
          <h2>Les variantes</h2>
          <div className="variant-list">
            {finishes.map((variant) => (
              <button
                key={variant.id}
                className="variant-button"
                aria-pressed={finish.id === variant.id}
                onClick={() => {
                  setZoom(1);
                  onFinishChange(variant.id);
                }}
              >
                <span className="variant-image">
                  <img src={variant.image} alt="" />
                  {validated && finish.id === variant.id && (
                    <span className="variant-check">
                      <Check size={12} />
                    </span>
                  )}
                </span>
                <span>{variant.name}</span>
              </button>
            ))}
          </div>
        </section>
      </div>

      <aside className="inspector" aria-label="Personnalisation du rendu">
        <section>
          <h2>Matière & finition</h2>
          <fieldset className="finish-options">
            <legend className="sr-only">Choisir une finition</legend>
            {finishes.map((variant) => (
              <label
                className={`finish-option ${finish.id === variant.id ? "is-selected" : ""}`}
                key={variant.id}
                title={variant.name}
              >
                <input
                  type="radio"
                  name="finish"
                  value={variant.id}
                  checked={finish.id === variant.id}
                  onChange={() => {
                    setZoom(1);
                    onFinishChange(variant.id);
                  }}
                />
                <span
                  className={`finish-swatch finish-${variant.id}`}
                  style={{ backgroundColor: variant.color }}
                />
                <span className="sr-only">{variant.name}</span>
              </label>
            ))}
          </fieldset>
          <p className="finish-name">{finish.name}</p>
          <p className="finish-description">{finish.description}</p>
        </section>

        <section className="intention-section">
          <label className="section-label" htmlFor="intention">
            Votre intention
          </label>
          <textarea
            id="intention"
            value={intention}
            onChange={(event) => onIntentionChange(event.target.value)}
            rows={4}
            maxLength={2000}
            placeholder="Décrivez la forme, la matière, l’ambiance…"
          />
        </section>

        <p className="reference-note">
          Les visuels présentés sont les références du designer.
        </p>

        <div className="inspector-actions">
          {validated && (
            <p className="validation-status">
              <Check size={16} /> Ce rendu est retenu
            </p>
          )}
          <button
            className="button button-primary w-full"
            onClick={validated ? onContinue : onValidate}
          >
            {validated ? "Continuer vers la 3D" : "Valider ce rendu"}
            <ArrowRight size={19} strokeWidth={1.6} />
          </button>
          <button
            className="button button-outline w-full"
            onClick={onShowSketch}
          >
            Voir le croquis original
          </button>
        </div>
      </aside>
    </div>
  );
}
