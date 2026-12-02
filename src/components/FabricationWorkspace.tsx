import { lazy, Suspense, useCallback, useState } from "react";
import { ArrowRight, Check, Download, Ruler } from "lucide-react";
import type { Project, ProductionSettings } from "../lib/api";
import { isCurrentManufacturingReport } from "../lib/api";
import { ManufacturingReview } from "./ManufacturingReview";
import { CornerTreatmentEditor } from "./CornerTreatmentEditor";
import { WorkshopChoices } from "./WorkshopChoices";
const ModelViewer = lazy(() => import("./ModelViewer"));
const fields = [
  ["stock_width", "Largeur du panneau"],
  ["stock_height", "Longueur du panneau"],
  ["tool_diameter", "Diamètre de fraise"],
  ["gap", "Espace entre pièces"],
  ["plies", "Nombre de plis de la coque"],
] as const;
interface Props {
  project: Project;
  busy: boolean;
  saving?: boolean;
  onSettings: (settings: ProductionSettings) => void;
  onGenerate: () => void;
  onValidate: () => void;
  onSummary: () => void;
  onRenders: () => void;
  onDraftChange?: (dirty: boolean) => void;
}
export function FabricationWorkspace({
  project,
  busy,
  saving = false,
  onSettings,
  onGenerate,
  onValidate,
  onSummary,
  onRenders,
  onDraftChange,
}: Props) {
  const [cornerDirty, setCornerDirty] = useState(false);
  const handleCornerDirty = useCallback(
    (dirty: boolean) => {
      setCornerDirty(dirty);
      if (dirty) setCheckedProduction(null);
      onDraftChange?.(dirty);
    },
    [onDraftChange],
  );
  const [checkedProduction, setCheckedProduction] = useState<string | null>(
    null,
  );
  const settings = project.production_settings ?? {};
  const result = project.production;
  const checked = Boolean(result && checkedProduction === result.id);
  const reportReady =
    isCurrentManufacturingReport(result?.metadata?.manufacturing) &&
    result.metadata.manufacturing.ready &&
    result.metadata.manufacturing.approval_ready;
  const batch = project.jobs.find(
    (j) => j.id === project.validated_variant_id && j.kind === "views",
  );
  const scene = project.jobs.find(
    (j) =>
      j.kind === "scene" &&
      j.status === "succeeded" &&
      j.parent_id === batch?.id &&
      j.id === project.validated_scene_id,
  );
  const ready =
    fields.every(
      ([key]) =>
        settings[key] !== undefined &&
        settings[key] !== "" &&
        Number.isFinite(Number(settings[key])) &&
        Number(settings[key]) > 0,
    ) &&
    Number.isInteger(Number(settings.plies)) &&
    Number(settings.plies) >= 2 &&
    Number(settings.plies) <= 20 &&
    Number(settings.gap) >= Number(settings.tool_diameter) &&
    (settings.assembly_notes?.trim().length ?? 0) >= 12;
  const update = (changes: Partial<ProductionSettings>) => {
    setCheckedProduction(null);
    onSettings({ ...settings, ...changes });
  };
  if (!project.geometry?.validated || !batch || !scene)
    return (
      <section className="canvas-panel empty-canvas">
        <Ruler size={38} />
        <h2>Terminer les vues du meuble</h2>
        <p>
          Contrôlez la forme, validez les quatre vues et créez la mise en
          situation avant de préparer les pièces.
        </p>
        <button className="button button-primary" onClick={onRenders}>
          Revenir aux rendus
          <ArrowRight size={17} />
        </button>
      </section>
    );
  return (
    <div className="workbench fabrication-workbench">
      <div className="preview-column">
        <section className="canvas-panel fabrication-preview">
          <div className="canvas-toolbar">
            Le modèle retenu · mêmes volumes que les quatre vues
          </div>
          <Suspense
            fallback={<div className="empty-canvas">Ouverture du modèle…</div>}
          >
            <ModelViewer
              key={project.geometry.id}
              url={batch.model_url ?? project.geometry.urls["model.glb"]}
            />
          </Suspense>
          <div className="model-downloads">
            <a
              className="button button-outline"
              href={batch.model_url ?? project.geometry.urls["model.glb"]}
              download="model.glb"
            >
              <Download size={16} />
              Télécharger le GLB
            </a>
            {result && (
              <a
                className="button button-outline"
                href={result.urls["model.step"]}
                download="model.step"
              >
                STEP facetté
              </a>
            )}
          </div>
        </section>
        {result && (
          <>
            <ManufacturingReview production={result} />
            {result.metadata?.manufacturing && (
              <CornerTreatmentEditor
                key={result.id}
                report={result.metadata.manufacturing}
                disabled={busy || saving}
                onDirtyChange={handleCornerDirty}
                onSave={(corner_plan) => update({ corner_plan })}
              />
            )}
            <section className="cutting-preview">
              <h2>Pièces de votre meuble</h2>
              {result.files
                .filter(
                  (f) =>
                    f.startsWith("cutting-") &&
                    f.endsWith(".svg") &&
                    !f.includes("-preview"),
                )
                .map((f) => (
                  <figure key={f}>
                    <figcaption>
                      Zone occupée · panneau{" "}
                      {f.replace("cutting-", "").replace(".svg", "")} · rouge :
                      découpe
                    </figcaption>
                    <img
                      src={
                        result.urls[f.replace(".svg", "-preview.svg")] ??
                        result.urls[f]
                      }
                      alt={`Placement des pièces sur le panneau ${f}`}
                    />
                  </figure>
                ))}
            </section>
            <details className="technical-plan">
              <summary>Plan technique et dimensions de contrôle</summary>
              <img
                src={result.urls["technical-plan.svg"]}
                alt="Projections du même modèle avec dimensions de contrôle"
              />
            </details>
            <a
              className="button button-outline"
              href={result.urls["assembly-guide.html"]}
              target="_blank"
              rel="noreferrer"
            >
              Lire le guide d’assemblage
              <ArrowRight size={17} />
            </a>
          </>
        )}
      </div>
      <aside className="inspector">
        <h2>Du modèle aux pièces</h2>
        <p className="body-note">
          La coque est développée suivant son profil, puis découpée en plis à
          lameller-coller. Les deux flancs restent des pièces planes. Vos choix
          d’atelier s’appliquent à ce meuble.
        </p>
        <button
          className="text-button"
          disabled={busy || cornerDirty}
          onClick={() =>
            update({
              stock_width: 1220,
              stock_height: 2440,
              tool_diameter: 6,
              gap: 15,
              plies: 3,
              bending: "laminated",
              assembly_notes:
                "Équerres démontables sous la coque ; positionnement et perçage sur gabarit après montage à blanc.",
            })
          }
        >
          Charger un exemple d’atelier
        </button>
        <div className="dimensions-form">
          {fields.map(([key, label]) => (
            <label key={key} htmlFor={`production-${key}`}>
              <span>{label}</span>
              <span className="dimension-input">
                <input
                  id={`production-${key}`}
                  type="number"
                  step={key === "plies" ? 1 : "any"}
                  min={key === "plies" ? 2 : 0.1}
                  max={key === "plies" ? 20 : undefined}
                  value={settings[key] ?? ""}
                  disabled={busy || cornerDirty}
                  placeholder="À choisir"
                  onChange={(e) => update({ [key]: e.target.value })}
                />
                <span>{key === "plies" ? "plis" : "mm"}</span>
              </span>
            </label>
          ))}
        </div>
        {Number(settings.gap) > 0 &&
          Number(settings.gap) < Number(settings.tool_diameter) && (
            <p className="quality-failed" role="alert">
              L’espace doit être au moins égal au diamètre de la fraise (
              {settings.tool_diameter} mm).
            </p>
          )}
        <p className="body-note">
          Épaisseur de chaque pli :{" "}
          {Number(settings.plies) > 0
            ? (
                project.geometry.spec.dimensions.shell_thickness /
                Number(settings.plies)
              ).toFixed(2)
            : "—"}{" "}
          mm. Cintrage sur moule à vérifier avec l’atelier.
        </p>
        <label className="section-label" htmlFor="assembly-notes">
          Fixations et principe d’assemblage choisis
        </label>
        <textarea
          id="assembly-notes"
          rows={5}
          value={settings.assembly_notes ?? ""}
          maxLength={2000}
          disabled={busy || cornerDirty}
          placeholder="Précisez les fixations, leur positionnement et la méthode de montage…"
          onChange={(e) =>
            update({ assembly_notes: e.target.value, bending: "laminated" })
          }
        />
        <p className="body-note">
          Les SVG/DXF contiennent les contours nominaux sans compensation. Les
          perçages dont la position n’est pas définie ne sont pas ajoutés. Le
          STEP conserve les facettes du modèle.
        </p>
        <WorkshopChoices
          value={settings.workshop ?? {}}
          disabled={busy || cornerDirty}
          onChange={(workshop) => update({ workshop })}
        />
        <button
          className="button button-primary w-full"
          disabled={!ready || busy || saving || cornerDirty}
          onClick={onGenerate}
        >
          {busy
            ? "Préparation des pièces…"
            : "Générer le dossier du même meuble"}
        </button>
        {result && (
          <div className="cad-validation">
            <label>
              <input
                type="checkbox"
                checked={!cornerDirty && (checked || result.validated)}
                disabled={busy || saving || result.validated || cornerDirty}
                onChange={(e) =>
                  setCheckedProduction(e.target.checked ? result.id : null)
                }
              />
              <span>
                J’ai contrôlé les pièces, les épaisseurs, la fraise, les
                espacements, les rayons, le cintrage et les fixations dans le
                modèle et le plan.
              </span>
            </label>
            {result.validated ? (
              <button
                className="button button-primary w-full"
                disabled={cornerDirty}
                onClick={onSummary}
              >
                Ouvrir la synthèse
                <ArrowRight size={17} />
              </button>
            ) : (
              <button
                className="button button-outline w-full"
                disabled={
                  !checked || !reportReady || busy || saving || cornerDirty
                }
                onClick={onValidate}
              >
                Valider le dossier
                <Check size={17} />
              </button>
            )}
          </div>
        )}
      </aside>
    </div>
  );
}
