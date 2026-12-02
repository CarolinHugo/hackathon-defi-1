import { useState } from "react";
import { ArrowRight, Check, LoaderCircle, Sparkles } from "lucide-react";
import { MaterialPicker, materialLabel } from "./MaterialPicker";
import type { Project, Job, Settings } from "../lib/api";
interface Props {
  project: Project;
  busy: boolean;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onEditGeometry?: () => void;
  onSettings: (settings: Settings) => void;
  onGenerate: (kind: Job["kind"]) => void;
  onValidate: (id: string) => void;
  onValidateScene?: (id: string) => void;
  onContinue: () => void;
  onShowSketch: () => void;
}
export function RenderWorkspace({
  project,
  busy,
  selectedId,
  onSelect,
  onEditGeometry,
  onSettings,
  onGenerate,
  onValidate,
  onValidateScene,
  onContinue,
  onShowSketch,
}: Props) {
  const [sceneMode, setSceneMode] = useState(false);
  const jobs = project.jobs ?? [];
  const batches = jobs.filter(
    (j) => j.kind === "views" && j.status === "succeeded",
  );
  const selected =
    batches.find((j) => j.id === selectedId) ??
    batches.find((j) => j.id === project.validated_variant_id) ??
    batches[0];
  const active = jobs.find(
    (j) => j.status === "queued" || j.status === "running",
  );
  const error = jobs[0]?.status === "failed" ? jobs[0] : null;
  const scenes = jobs.filter(
    (j) =>
      j.kind === "scene" &&
      j.status === "succeeded" &&
      j.parent_id === project.validated_variant_id,
  );
  const matching = Boolean(
    selected &&
    project.geometry?.validated &&
    !project.geometry.dirty &&
    selected.geometry?.id === project.geometry.id &&
    JSON.stringify(selected.settings.material) ===
      JSON.stringify(project.settings.material) &&
    selected.sketch.id === project.clean_validation?.asset.id &&
    selected.views?.length === 4,
  );
  const validated = matching && project.validated_variant_id === selected?.id;
  return (
    <div className="workbench">
      <div className="preview-column">
        <section
          className="canvas-panel"
          aria-label="Les quatre vues du meuble"
        >
          <div className="canvas-toolbar">
            <div className="view-switch">
              <button
                aria-pressed={!sceneMode}
                onClick={() => setSceneMode(false)}
              >
                Quatre vues
              </button>
              <button
                aria-pressed={sceneMode}
                onClick={() => setSceneMode(true)}
              >
                En situation
              </button>
            </div>
            <span className="body-note">Même modèle · même matière</span>
          </div>
          {sceneMode ? (
            <div className="scene-gallery">
              {scenes.length ? (
                scenes.map((j) => (
                  <figure key={j.id}>
                    <img
                      className="generated-photo"
                      src={j.output!.url}
                      alt="Meuble validé dans le décor choisi"
                    />
                    <figcaption>{j.settings.scene}</figcaption>
                    <button
                      className="button button-outline"
                      disabled={busy || project.validated_scene_id === j.id}
                      onClick={() => onValidateScene?.(j.id)}
                    >
                      {project.validated_scene_id === j.id
                        ? "Situation retenue"
                        : "Retenir cette mise en situation"}
                    </button>
                  </figure>
                ))
              ) : (
                <div className="empty-canvas">
                  <Sparkles size={32} />
                  <p>Créez un décor pour le meuble validé.</p>
                </div>
              )}
            </div>
          ) : selected ? (
            <div className="four-view-grid">
              {selected.views?.map((v) => (
                <figure key={v.key}>
                  <img
                    src={v.asset.url}
                    alt={`Vue ${v.name.toLowerCase()} du même meuble`}
                  />
                  <figcaption>{v.name}</figcaption>
                </figure>
              ))}
            </div>
          ) : (
            <div className="empty-canvas">
              <Sparkles size={36} />
              <p>Les quatre vues apparaîtront ici après le calcul du lot.</p>
            </div>
          )}
        </section>
        {active && (
          <div className="job-status" role="status">
            <LoaderCircle className="spin" size={18} />
            <span>{active.phase}</span>
          </div>
        )}
        {error && !active && (
          <div className="job-error" role="alert">
            <strong>Opération interrompue</strong>
            <p>{error.error}</p>
          </div>
        )}
        <section className="variants generated-variants">
          <h2>
            Lots de vues <small>{batches.length}</small>
          </h2>
          <div className="variant-list">
            {batches.map((j, i) => (
              <button
                className="variant-button"
                key={j.id}
                aria-pressed={selected?.id === j.id}
                onClick={() => {
                  onSelect(j.id);
                  setSceneMode(false);
                }}
              >
                <span className="variant-image">
                  <img src={j.output!.url} alt="" />
                  {j.id === project.validated_variant_id && (
                    <span className="variant-check">
                      <Check size={12} />
                    </span>
                  )}
                </span>
                <span>
                  {materialLabel(j.settings.material)} · {batches.length - i}
                </span>
              </button>
            ))}
          </div>
        </section>
      </div>
      <aside className="inspector" aria-label="Personnalisation du rendu">
        <button className="text-button" onClick={onEditGeometry}>
          Contrôler la forme et les proportions
        </button>
        {!sceneMode ? (
          <>
            <MaterialPicker
              value={project.settings.material}
              onChange={(material) =>
                onSettings({ ...project.settings, material })
              }
            />
            <p className="body-note">
              Face, profil, dessus et perspective sont calculés ensemble sur
              fond blanc depuis la forme contrôlée. Les contours restent
              identiques dans toutes les vues.
            </p>
            <button
              className="button button-primary w-full"
              onClick={() => onGenerate("views")}
              disabled={
                busy ||
                Boolean(active) ||
                !project.geometry?.validated ||
                project.geometry.dirty
              }
            >
              <Sparkles size={17} />
              Générer les quatre vues
            </button>
            {selected && !matching && (
              <p className="body-note">
                Ce lot correspond à une autre forme ou matière. Recalculez les
                quatre vues avec vos choix actuels.
              </p>
            )}
            {validated && (
              <p className="validation-status">
                <Check size={16} />
                Les quatre vues sont retenues
              </p>
            )}
            <button
              className="button button-outline w-full"
              disabled={busy || !matching || validated}
              onClick={() => onValidate(selected!.id)}
            >
              Valider les quatre vues
              <Check size={17} />
            </button>
          </>
        ) : (
          <>
            <h2>Votre meuble en situation</h2>
            <p className="body-note">
              La perspective validée est détourée puis posée sur un décor créé
              localement. Contrôlez les contours et le contact au sol.
            </p>
            <label className="section-label" htmlFor="scene">
              Votre décor
            </label>
            <textarea
              id="scene"
              rows={5}
              value={project.settings.scene}
              maxLength={1000}
              onChange={(e) =>
                onSettings({ ...project.settings, scene: e.target.value })
              }
            />
            <button
              className="button button-primary w-full"
              onClick={() => onGenerate("scene")}
              disabled={
                busy || Boolean(active) || !project.validated_variant_id
              }
            >
              <Sparkles size={17} />
              Créer la mise en situation
            </button>
          </>
        )}
        <div className="inspector-actions">
          <button
            className="button button-outline w-full"
            disabled={
              !project.validated_variant_id ||
              !project.geometry?.validated ||
              !project.validated_scene_id
            }
            onClick={onContinue}
          >
            Continuer vers la fabrication
            <ArrowRight size={17} />
          </button>
          <button className="text-button" onClick={onShowSketch}>
            Revoir le croquis
            <ArrowRight size={15} />
          </button>
        </div>
      </aside>
    </div>
  );
}
