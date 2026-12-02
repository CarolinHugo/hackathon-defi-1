import { lazy, Suspense, useState } from "react";
import { Box, Check, Download, LoaderCircle, Ruler } from "lucide-react";
import type { Dimensions } from "../data";
import type { Project } from "../lib/api";

const ModelViewer = lazy(() => import("./ModelViewer"));
const fields = [
  ["height", "Hauteur totale"],
  ["width", "Largeur"],
  ["depth", "Profondeur"],
  ["thickness", "Épaisseur du panneau"],
  ["seatHeight", "Hauteur d’assise"],
  ["railWidth", "Largeur des montants"],
] as const;
const tooling = [
  ["stockWidth", "Largeur du panneau"],
  ["stockHeight", "Longueur du panneau"],
  ["toolDiameter", "Diamètre de fraise"],
  ["screwDiameter", "Diamètre de vis"],
  ["clearance", "Jeu de passage des vis"],
] as const;
const example: Dimensions = {
  height: "800",
  width: "500",
  depth: "450",
  thickness: "18",
  seatHeight: "450",
  railWidth: "70",
  stockWidth: "1220",
  stockHeight: "2440",
  toolDiameter: "6",
  screwDiameter: "4",
  clearance: "0.5",
  assembly: "screws",
};

interface Props {
  project: Project;
  busy: boolean;
  saving?: boolean;
  onExport?: () => void;
  onDimensionsChange: (dimensions: Dimensions) => void;
  onGenerate: (confirmed: boolean) => void;
  onValidate: () => void;
}

export function FabricationWorkspace({
  project,
  busy,
  saving = false,
  onExport,
  onDimensionsChange,
  onGenerate,
  onValidate,
}: Props) {
  const [confirmed, setConfirmed] = useState(Boolean(project.cad));
  const [checked, setChecked] = useState(false);
  const dimensions = project.dimensions;
  const cad = project.cad;
  const activeTooling = tooling.filter(
    ([key]) =>
      dimensions.assembly !== "manual" ||
      (key !== "screwDiameter" && key !== "clearance"),
  );
  const ready =
    [...fields, ...activeTooling].every(
      ([key]) =>
        dimensions[key] !== undefined &&
        dimensions[key] !== "" &&
        Number.isFinite(Number(dimensions[key])) &&
        (key === "clearance"
          ? Number(dimensions[key]) >= 0
          : Number(dimensions[key]) > 0),
    ) && Boolean(dimensions.assembly);
  function input(key: keyof Dimensions, label: string) {
    return (
      <label key={key} htmlFor={`dimension-${key}`}>
        <span>{label}</span>
        <span className="dimension-input">
          <input
            id={`dimension-${key}`}
            type="number"
            min={key === "clearance" ? 0 : 0.1}
            step="any"
            required
            value={dimensions[key] ?? ""}
            placeholder="À choisir"
            disabled={busy}
            onChange={(e) => {
              setChecked(false);
              onDimensionsChange({ ...dimensions, [key]: e.target.value });
            }}
          />
          <span>mm</span>
        </span>
      </label>
    );
  }
  return (
    <div className="workbench fabrication-workbench">
      <div className="preview-column">
        <section className="canvas-panel fabrication-preview">
          <div className="canvas-toolbar sketch-toolbar">
            <span className="flex items-center gap-2">
              <Box size={17} />
              {cad
                ? "Votre gabarit paramétrique"
                : "Construire un premier modèle"}
            </span>
          </div>
          {cad ? (
            <Suspense
              fallback={
                <div className="empty-canvas">Ouverture de l’aperçu 3D…</div>
              }
            >
              <ModelViewer key={cad.id} url={cad.urls["chair.glb"]} />
            </Suspense>
          ) : (
            <div className="empty-canvas">
              <Box size={42} strokeWidth={1} />
              <h2>De vos dimensions aux pièces</h2>
              <p>
                Choisissez le gabarit et vos paramètres pour voir le modèle 3D.
              </p>
            </div>
          )}
        </section>
        {busy && (
          <div className="job-status" role="status">
            <LoaderCircle className="spin" size={18} />
            <span>Construction du modèle et préparation des pièces…</span>
          </div>
        )}
        {cad && (
          <>
            <section className="cutting-preview">
              <div>
                <h2>Pièces sur le panneau</h2>
                <small>Contours en rouge · perçages en bleu</small>
              </div>
              <img
                src={cad.urls["cutting-preview.svg"]}
                alt="Plan de placement des cinq pièces à découper sur le panneau choisi"
              />
            </section>
            <details className="technical-plan">
              <summary>Voir le plan de contrôle et la nomenclature</summary>
              <img
                src={cad.urls["technical-plan.svg"]}
                alt="Plan coté de contrôle, vues face, profil, dessus et nomenclature"
              />
            </details>
            <div className="fabrication-note">
              <Ruler size={18} />
              <p>
                STEP · GLB · SVG · DXF · paramètres JSON · plan de contrôle. Les
                calques CUT et DRILL séparent découpe et perçage. La
                compensation et les parcours restent à préparer en FAO.
              </p>
            </div>
          </>
        )}
      </div>
      <aside className="inspector">
        <h2>Préparer la fabrication</h2>
        <label className="select-field" htmlFor="construction">
          Gabarit de construction
          <select
            id="construction"
            value={confirmed ? "panel-chair-v1" : ""}
            disabled={busy}
            onChange={(e) => {
              setConfirmed(Boolean(e.target.value));
              setChecked(false);
            }}
          >
            <option value="">Choisir un gabarit</option>
            <option value="panel-chair-v1">Chaise en panneaux droits</option>
          </select>
        </label>
        <p className="body-note">
          Ce gabarit de cinq pièces est indépendant de la coque courbe Atto.
          Réglez ses proportions et son assemblage avant de le valider.
        </p>
        <button
          className="text-button example-button"
          disabled={busy}
          onClick={() => {
            setChecked(false);
            onDimensionsChange(example);
          }}
        >
          Charger des valeurs d’exemple
        </button>
        <form
          className="dimensions-form"
          onSubmit={(e) => {
            e.preventDefault();
            if (ready && confirmed) {
              setChecked(false);
              onGenerate(confirmed);
            }
          }}
        >
          {fields.map(([key, label]) => input(key, label))}
          <details className="tooling-fields" open={!ready}>
            <summary>Panneau, assemblage et outillage</summary>
            <label className="select-field" htmlFor="assembly">
              Principe d’assemblage
              <select
                id="assembly"
                value={dimensions.assembly ?? ""}
                disabled={busy}
                onChange={(e) => {
                  setChecked(false);
                  onDimensionsChange({
                    ...dimensions,
                    assembly: e.target.value as Dimensions["assembly"],
                  });
                }}
              >
                <option value="">À choisir</option>
                <option value="screws">Vissé · perçages sur les flancs</option>
                <option value="manual">À définir · sans perçages</option>
              </select>
            </label>
            {activeTooling.map(([key, label]) => input(key, label))}
            <p className="body-note">
              Les avant-trous sur chants et la quincaillerie se préparent au
              montage. Les trous de vis utilisent un outil de perçage dédié.
            </p>
          </details>
          <button
            className="button button-primary w-full"
            type="submit"
            disabled={!ready || !confirmed || busy || saving}
          >
            <Box size={17} />
            {cad ? "Régénérer le modèle" : "Construire le modèle 3D"}
          </button>
        </form>
        {cad && (
          <div className="cad-validation">
            <label>
              <input
                type="checkbox"
                checked={checked || cad.validated}
                disabled={busy || saving || cad.validated}
                onChange={(e) => setChecked(e.target.checked)}
              />
              <span>
                J’ai contrôlé les dimensions, les pièces, le matériau et le
                principe d’assemblage de ce gabarit.
              </span>
            </label>
            {cad.validated ? (
              <>
                <p className="validation-status">
                  <Check size={16} />
                  Modèle contrôlé et retenu
                </p>
                <button
                  className="button button-primary w-full"
                  disabled={busy || saving}
                  onClick={onExport}
                >
                  <Download size={17} />
                  Télécharger le dossier
                </button>
              </>
            ) : (
              <button
                className="button button-outline w-full"
                disabled={!checked || busy || saving}
                onClick={onValidate}
              >
                Valider le modèle et les pièces
                <Check size={17} />
              </button>
            )}
          </div>
        )}
      </aside>
    </div>
  );
}
