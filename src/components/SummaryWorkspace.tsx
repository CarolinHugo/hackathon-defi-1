import { lazy, Suspense } from "react";
import { ArrowRight, Check, Download } from "lucide-react";
import { materialLabel } from "./MaterialPicker";
import type { Project } from "../lib/api";
import { isCurrentManufacturingReport } from "../lib/api";
const ModelViewer = lazy(() => import("./ModelViewer"));
interface Props {
  project: Project;
  busy: boolean;
  onPackage: () => void;
  onStage: (stage: Project["stage"]) => void;
}
export function SummaryWorkspace({ project, busy, onPackage, onStage }: Props) {
  const batch = project.jobs.find(
    (j) => j.id === project.validated_variant_id && j.kind === "views",
  );
  const scenes = project.jobs.filter(
    (j) =>
      j.kind === "scene" &&
      j.status === "succeeded" &&
      j.parent_id === batch?.id &&
      j.id === project.validated_scene_id,
  );
  const production = project.production;
  const report = production?.metadata?.manufacturing;
  const outdatedReport = Boolean(
    report &&
    (!isCurrentManufacturingReport(report) ||
      !report.ready ||
      !report.approval_ready),
  );
  const ready = Boolean(
    batch &&
    scenes.length &&
    project.geometry?.validated &&
    !project.geometry.dirty &&
    production?.validated &&
    !outdatedReport &&
    production.geometry_id === project.geometry.id &&
    production.batch_id === batch.id,
  );
  return (
    <div className="designer-summary">
      <div className="summary-intro">
        <div>
          <span className="eyebrow">Fiche du designer</span>
          <h2>Du premier trait au meuble.</h2>
          <p>
            {materialLabel(project.settings.material)} · choix et fichiers
            conservés sur cette machine.
          </p>
        </div>
        <button
          className="button button-primary"
          disabled={!ready || busy}
          onClick={onPackage}
        >
          <Download size={18} />
          Télécharger le package de production
        </button>
      </div>
      {!ready && (
        <div className="summary-progress">
          <p>
            La synthèse se complète à chaque validation. Le package réunit les
            fichiers du même meuble une fois le dossier contrôlé.
          </p>
          <button
            className="text-button"
            onClick={() =>
              onStage(
                !project.clean_validation
                  ? "sketch"
                  : !batch || !scenes.length
                    ? "renders"
                    : "fabrication",
              )
            }
          >
            {outdatedReport
              ? "Mettre à jour le dossier CNC"
              : "Continuer le projet"}
            <ArrowRight size={17} />
          </button>
        </div>
      )}
      <div className="summary-before-after">
        <section className="canvas-panel">
          <div className="canvas-toolbar">
            <h3>Avant · croquis original</h3>
          </div>
          {project.original ? (
            <img
              src={project.original.url}
              alt="Croquis original avant préparation"
            />
          ) : (
            <p className="body-note">Importez votre croquis.</p>
          )}
        </section>
        <section className="canvas-panel">
          <div className="canvas-toolbar">
            <h3>Le trait retenu</h3>
            {project.clean_validation && <Check size={17} />}
          </div>
          {project.clean_validation ? (
            <img
              src={project.clean_validation.asset.url}
              alt="Croquis propre choisi et validé"
            />
          ) : (
            <p className="body-note">Aucun croquis propre validé.</p>
          )}
        </section>
      </div>
      <section className="canvas-panel">
        <div className="canvas-toolbar">
          <h3>Après · les quatre vues retenues</h3>
          {batch && <Check size={17} />}
        </div>
        {batch ? (
          <div className="four-view-grid">
            {batch.views?.map((v) => (
              <figure key={v.key}>
                <img
                  src={v.asset.url}
                  alt={`Rendu final ${v.name.toLowerCase()}`}
                />
                <figcaption>{v.name}</figcaption>
              </figure>
            ))}
          </div>
        ) : (
          <p className="summary-empty">
            Validez le lot face, profil, dessus et perspective.
          </p>
        )}
      </section>
      <section className="canvas-panel">
        <div className="canvas-toolbar">
          <h3>Le meuble en situation</h3>
        </div>
        {scenes.length ? (
          <div className="summary-lifestyle">
            {scenes.map((j) => (
              <figure key={j.id}>
                <img
                  src={j.output!.url}
                  alt="Rendu final du meuble en situation"
                />
                <figcaption>{j.settings.scene}</figcaption>
              </figure>
            ))}
          </div>
        ) : (
          <p className="summary-empty">
            La mise en situation apparaîtra après création de votre décor.
          </p>
        )}
      </section>
      {project.geometry?.validated && (
        <section className="canvas-panel fabrication-preview">
          <div className="canvas-toolbar">
            <h3>Explorer le modèle retenu</h3>
            <a
              href={batch?.model_url ?? project.geometry.urls["model.glb"]}
              download="model.glb"
            >
              GLB
              <Download size={14} />
            </a>
          </div>
          <Suspense
            fallback={<div className="empty-canvas">Ouverture du modèle…</div>}
          >
            <ModelViewer
              key={project.geometry.id}
              url={batch?.model_url ?? project.geometry.urls["model.glb"]}
            />
          </Suspense>
          <p className="summary-model-note">
            Reconstruction assistée par tracés. Dimensions saisies ou confirmées
            par le designer. Coque à simple courbure et deux flancs plans.
          </p>
        </section>
      )}
      {production?.validated && (
        <section className="canvas-panel summary-files">
          <h3>Le dossier contrôlé</h3>
          <p>
            Modèle GLB et STEP facetté, pièces SVG/DXF par épaisseur, plan de
            contrôle, profil de cintrage, paramètres JSON et guide d’assemblage.
          </p>
          <div>
            <a
              className="button button-outline"
              href={production.urls["technical-plan.svg"]}
              target="_blank"
              rel="noreferrer"
            >
              Voir le plan
            </a>
            <a
              className="button button-outline"
              href={production.urls["assembly-guide.html"]}
              target="_blank"
              rel="noreferrer"
            >
              Guide d’assemblage
            </a>
          </div>
        </section>
      )}
      <p className="summary-credit">
        Références Atto © Anthony, fournies pour le hackathon. Contours nominaux
        à préparer en FAO ; cintrage, fixation et résistance à contrôler en
        atelier.
      </p>
    </div>
  );
}
