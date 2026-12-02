import { Box, Download, FileBox, Ruler, Scissors } from "lucide-react";
import { hasCompleteDimensions } from "../data";
import type { Dimensions } from "../data";

interface FabricationWorkspaceProps {
  dimensions: Dimensions;
  onDimensionsChange: (dimensions: Dimensions) => void;
  onExport: () => void;
}

const fields: { key: keyof Dimensions; label: string }[] = [
  { key: "height", label: "Hauteur totale" },
  { key: "width", label: "Largeur" },
  { key: "depth", label: "Profondeur" },
  { key: "thickness", label: "Épaisseur du panneau" },
];

export function FabricationWorkspace({
  dimensions,
  onDimensionsChange,
  onExport,
}: FabricationWorkspaceProps) {
  return (
    <div className="workbench">
      <div className="preview-column">
        <section className="canvas-panel fabrication-preview">
          <div className="canvas-toolbar sketch-toolbar">
            <span className="flex items-center gap-2">
              <Box size={17} strokeWidth={1.6} />
              Référence de modélisation
            </span>
          </div>
          <figure className="fabrication-canvas">
            <img
              src="/assets/atto-rhino.jpg"
              alt="Modèle de référence de la chaise Atto dans Rhino, fourni par Anthony"
            />
            <figcaption>Modèle de référence dans Rhino · Anthony</figcaption>
          </figure>
        </section>
        <div className="production-outputs">
          <div>
            <FileBox size={22} strokeWidth={1.4} />
            <span>
              Modèle 3D<small>STEP · GLB</small>
            </span>
            <span className="output-status">À générer</span>
          </div>
          <div>
            <Scissors size={22} strokeWidth={1.4} />
            <span>
              Pièces de découpe<small>SVG · DXF</small>
            </span>
            <span className="output-status">À générer</span>
          </div>
        </div>
      </div>
      <aside className="inspector">
        <h2>Préparer la fabrication</h2>
        <p className="body-note dimensions-note">
          Renseignez les dimensions avec le designer avant de construire le
          modèle.
        </p>
        <form
          className="dimensions-form"
          onSubmit={(event) => {
            event.preventDefault();
            if (hasCompleteDimensions(dimensions)) onExport();
          }}
        >
          {fields.map((field) => (
            <label key={field.key} htmlFor={`dimension-${field.key}`}>
              <span>{field.label}</span>
              <span className="dimension-input">
                <input
                  id={`dimension-${field.key}`}
                  type="number"
                  min="0.1"
                  step="any"
                  required
                  value={dimensions[field.key]}
                  placeholder="À préciser"
                  onChange={(event) =>
                    onDimensionsChange({
                      ...dimensions,
                      [field.key]: event.target.value,
                    })
                  }
                />
                <span>mm</span>
              </span>
            </label>
          ))}
          <div className="fabrication-note">
            <Ruler size={18} strokeWidth={1.6} />
            <p>
              Les dimensions saisies seront exportées en JSON pour préparer la
              CAO.
            </p>
          </div>
          <div className="inspector-actions">
            <p className="reference-note">Modules 3D et CNC à connecter.</p>
            <button
              className="button button-primary w-full"
              type="submit"
              disabled={!hasCompleteDimensions(dimensions)}
            >
              <Download size={17} />
              Exporter les paramètres
            </button>
          </div>
        </form>
      </aside>
    </div>
  );
}
