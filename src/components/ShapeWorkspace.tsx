import { lazy, Suspense, useRef, useState } from "react";
import { ArrowRight, Check, LoaderCircle, PencilRuler } from "lucide-react";
import { GeometryQuality } from "./GeometryQuality";
import { TracePreview } from "./TracePreview";
import { TraceEditor, emptyTraces, traceGroups } from "./TraceEditor";
import type {
  FitProposal,
  GeometryDimension,
  GeometryDraft,
  Project,
  SourceSpec,
  TraceSet,
} from "../lib/api";

const ModelViewer = lazy(() => import("./ModelViewer"));
const dimensionsFields: { key: GeometryDimension; label: string }[] = [
  { key: "width", label: "Largeur hors tout" },
  { key: "height", label: "Hauteur totale" },
  { key: "depth", label: "Profondeur hors tout" },
  { key: "seat_height", label: "Hauteur d’assise" },
  { key: "shell_thickness", label: "Épaisseur de coque" },
  { key: "frame_thickness", label: "Épaisseur des flancs" },
  { key: "frame_width", label: "Largeur du piètement" },
  { key: "frame_inset", label: "Retrait des flancs" },
];
const exampleDimensions = {
  width: "500",
  height: "800",
  depth: "450",
  seat_height: "450",
  shell_thickness: "9",
  frame_thickness: "18",
  frame_width: "32",
  frame_inset: "12",
};
interface Props {
  project: Project;
  busy: boolean;
  saving: boolean;
  onPropose: () => void;
  onSaveDraft: (draft: GeometryDraft) => void;
  onFit?: (spec: SourceSpec) => Promise<FitProposal>;
  onBuild: (spec: SourceSpec) => void;
  onValidate: () => void;
  onContinue: () => void;
  onSketch: () => void;
}

export function ShapeWorkspace({
  project,
  busy,
  saving,
  onPropose,
  onSaveDraft,
  onBuild,
  onFit,
  onValidate,
  onContinue,
  onSketch,
}: Props) {
  const source = project.clean_validation?.asset;
  const initial = project.geometry_draft ?? project.geometry?.spec;
  const [traces, setTraces] = useState<TraceSet>(
    initial?.traces ?? emptyTraces(),
  );
  const [dimensions, setDimensions] = useState<
    Record<GeometryDimension, string | number>
  >(
    initial?.dimensions ??
      (Object.fromEntries(
        dimensionsFields.map(({ key }) => [key, ""]),
      ) as Record<GeometryDimension, string>),
  );
  const [checked, setChecked] = useState(false);
  const [fit, setFit] = useState<FitProposal | null>(null);
  const [fitError, setFitError] = useState("");
  const [fitting, setFitting] = useState(false);
  const fitGeneration = useRef(0);
  function invalidateFit() {
    fitGeneration.current++;
    setFit(null);
    setFitError("");
  }
  function currentSpec(): SourceSpec {
    return {
      source_asset_id: source!.id,
      traces,
      dimensions: Object.fromEntries(
        dimensionsFields.map(({ key }) => [key, Number(dimensions[key])]),
      ) as SourceSpec["dimensions"],
    };
  }
  const currentFit = fit && fit.base_revision === project.revision ? fit : null;
  async function proposeFit() {
    if (!onFit || !source) return;
    const generation = ++fitGeneration.current;
    const input = currentSpec();
    setFitting(true);
    setFit(null);
    setFitError("");
    try {
      const response = await onFit(input);
      if (generation !== fitGeneration.current) return;
      if (
        response.spec.source_asset_id !== input.source_asset_id ||
        dimensionsFields.some(
          ({ key }) => response.spec.dimensions[key] !== input.dimensions[key],
        )
      ) {
        setFitError(
          "La proposition ne correspond pas au croquis ou aux dimensions choisies. Relancez le calcul.",
        );
        return;
      }
      setFit(response);
    } catch (error) {
      if (generation === fitGeneration.current)
        setFitError(
          error instanceof Error ? error.message : "Ajustement indisponible.",
        );
    } finally {
      setFitting(false);
    }
  }

  const jobs = project.jobs ?? [];
  const active = jobs.find(
    (j) => j.status === "queued" || j.status === "running",
  );
  const proposal = jobs.find(
    (j) =>
      j.kind === "trace" &&
      j.status === "succeeded" &&
      j.sketch.id === source?.id &&
      j.result?.traces,
  );
  function updateTraces(value: TraceSet) {
    invalidateFit();
    setChecked(false);
    setTraces(value);
    if (source)
      onSaveDraft({ source_asset_id: source.id, traces: value, dimensions });
  }
  function updateDimensions(value: typeof dimensions) {
    invalidateFit();
    setChecked(false);
    setDimensions(value);
    if (source)
      onSaveDraft({ source_asset_id: source.id, traces, dimensions: value });
  }
  const draftMatches = Boolean(
    project.geometry &&
    JSON.stringify(traces) === JSON.stringify(project.geometry.spec.traces) &&
    dimensionsFields.every(
      ({ key }) =>
        dimensions[key] !== "" &&
        Number(dimensions[key]) === project.geometry!.spec.dimensions[key],
    ),
  );
  const ready =
    dimensionsFields.every(
      ({ key }) =>
        dimensions[key] !== "" &&
        Number.isFinite(Number(dimensions[key])) &&
        (key === "frame_inset"
          ? Number(dimensions[key]) >= 0
          : Number(dimensions[key]) > 0),
    ) &&
    traceGroups.every(
      ({ key, minimum }) =>
        (traces[key]?.length ?? 0) >= minimum &&
        (!key.endsWith("_quad") || traces[key]?.length === 4),
    );
  if (!source)
    return (
      <div className="empty-canvas">
        <PencilRuler size={38} />
        <p>Validez le croquis propre avant de contrôler sa forme.</p>
        <button className="button button-primary" onClick={onSketch}>
          Préparer le croquis
        </button>
      </div>
    );
  return (
    <div className="workbench shape-workbench">
      <div className="preview-column">
        <section className="canvas-panel shape-source">
          <div className="canvas-toolbar">
            <span>La forme, sur votre croquis</span>
            <button className="text-button" onClick={onSketch}>
              Revoir le croquis
            </button>
          </div>
          <TracePreview
            source={source}
            traces={traces}
            proposed={currentFit?.ready ? currentFit.spec.traces : undefined}
          />
          <details className="manual-traces">
            <summary>Ajuster manuellement les tracés</summary>
            <TraceEditor
              source={source}
              traces={traces}
              onChange={updateTraces}
              disabled={busy}
            />
          </details>
        </section>
        {active && (
          <div className="job-status" role="status">
            <LoaderCircle className="spin" size={18} />
            <span>{active.phase}</span>
          </div>
        )}
        {project.geometry && (
          <section className="canvas-panel fabrication-preview">
            <div className="canvas-toolbar">
              <span>
                {project.geometry.dirty || !draftMatches
                  ? "Tracés modifiés · recalculer la forme"
                  : "Aperçu de la forme à contrôler"}
              </span>
            </div>
            <Suspense
              fallback={
                <div className="empty-canvas">Ouverture du modèle…</div>
              }
            >
              <ModelViewer
                key={project.geometry.id}
                url={project.geometry.urls["model.glb"]}
              />
            </Suspense>
          </section>
        )}
      </div>
      <aside className="inspector">
        <h2>Conserver votre meuble</h2>
        <p className="body-note">
          Choisissez vos dimensions, comparez les contours au croquis et
          demandez un ajustement des appuis. Vous pourrez examiner le modèle
          avant de le valider.
        </p>
        <p className="body-note">
          Construction actuelle · coque cintrée suivant un profil et deux flancs
          plans. Vérifiez que cette construction correspond à votre dessin.
        </p>
        <button
          className="button button-outline w-full"
          onClick={onPropose}
          disabled={busy || Boolean(active)}
        >
          Proposer les tracés localement
        </button>
        {proposal?.result && (
          <div className="trace-proposal">
            <p>{proposal.result.reason}</p>
            {proposal.result.warnings?.map((warning, i) => (
              <p key={i}>{warning}</p>
            ))}
            <button
              className="text-button"
              onClick={() => updateTraces(proposal.result!.traces!)}
            >
              Utiliser cette proposition
            </button>
          </div>
        )}
        <h3 className="shape-dimensions-heading">Vos dimensions en mm</h3>
        <button
          className="text-button"
          disabled={busy}
          onClick={() => updateDimensions(exampleDimensions)}
        >
          Charger des dimensions d’exemple
        </button>
        <div className="dimensions-form">
          {dimensionsFields.map(({ key, label }) => (
            <label key={key} htmlFor={`shape-${key}`}>
              <span>{label}</span>
              <span className="dimension-input">
                <input
                  id={`shape-${key}`}
                  type="number"
                  step="any"
                  min={key === "frame_inset" ? 0 : 0.1}
                  value={dimensions[key]}
                  disabled={busy}
                  placeholder="À choisir"
                  onChange={(e) =>
                    updateDimensions({ ...dimensions, [key]: e.target.value })
                  }
                />
                <span>mm</span>
              </span>
            </label>
          ))}
        </div>
        {proposal?.result?.visible_dimensions &&
          proposal.result.visible_dimensions.length > 0 && (
            <details className="detected-dimensions">
              <summary>Cotes lues dans le dessin</summary>
              {proposal.result.visible_dimensions.map((measure, i) => (
                <p key={i}>
                  {measure.source_text} · confiance{" "}
                  {Math.round(measure.confidence * 100)} %{" "}
                  <button
                    className="text-button"
                    disabled={
                      !dimensionsFields.some((f) => f.key === measure.field) ||
                      !["mm", "cm", "m"].includes(measure.unit)
                    }
                    onClick={() =>
                      updateDimensions({
                        ...dimensions,
                        [measure.field]:
                          measure.value *
                          ({ mm: 1, cm: 10, m: 1000 }[measure.unit] ?? 1),
                      })
                    }
                  >
                    Utiliser cette cote
                  </button>
                </p>
              ))}
            </details>
          )}
        {onFit && (
          <section className="fitting-controls">
            <button
              className="button button-primary w-full"
              disabled={!ready || busy || saving || fitting || Boolean(active)}
              onClick={() => void proposeFit()}
            >
              {fitting ? (
                <>
                  <LoaderCircle className="spin" size={17} />
                  Recherche des appuis…
                </>
              ) : (
                <>Proposer un ajustement des appuis</>
              )}
            </button>
            <p className="body-note">
              La proposition conserve vos dimensions, la coque et l’ouverture.
              Seul le chemin des flancs peut être ajusté, dans une marge limitée
              autour du tracé.
            </p>
            {fitError && (
              <p className="job-error" role="alert">
                {fitError}
              </p>
            )}
            {currentFit && (
              <div className="fit-result" role="status">
                <p>{currentFit.reason}</p>
                {currentFit.quality && (
                  <GeometryQuality value={currentFit.quality} />
                )}
                <p className="body-note">
                  {currentFit.changes.length
                    ? `${currentFit.changes.length} repères d’appui ajustés · dimensions conservées.`
                    : currentFit.ready
                      ? "Aucun ajustement nécessaire."
                      : "Aucun ajustement automatique proposé. Corrigez les tracés manuellement."}
                </p>
                {currentFit.ready && (
                  <button
                    className="button button-primary w-full"
                    disabled={busy || saving || fitting}
                    onClick={() => {
                      const accepted = currentFit.spec;
                      setChecked(false);
                      setTraces(accepted.traces);
                      invalidateFit();
                      onBuild(accepted);
                    }}
                  >
                    Utiliser ces appuis et voir le modèle
                    <ArrowRight size={17} />
                  </button>
                )}
              </div>
            )}
          </section>
        )}
        {project.geometry &&
          !project.geometry.dirty &&
          draftMatches &&
          project.geometry.quality && (
            <GeometryQuality
              value={project.geometry.quality}
              url={project.geometry.urls["quality.json"]}
            />
          )}
        <button
          className="button button-primary w-full shape-build"
          disabled={!ready || busy || saving}
          onClick={() => {
            setChecked(false);
            onBuild({
              source_asset_id: source.id,
              traces,
              dimensions: Object.fromEntries(
                dimensionsFields.map(({ key }) => [
                  key,
                  Number(dimensions[key]),
                ]),
              ) as SourceSpec["dimensions"],
            });
          }}
        >
          <PencilRuler size={17} />
          Calculer la forme depuis les tracés
        </button>
        {project.geometry && !project.geometry.dirty && draftMatches && (
          <div className="cad-validation">
            <label>
              <input
                type="checkbox"
                checked={checked || project.geometry.validated}
                disabled={busy || project.geometry.validated}
                onChange={(e) => setChecked(e.target.checked)}
              />
              <span>
                J’ai comparé le croquis, les contours, les ouvertures et les
                proportions de l’aperçu.
              </span>
            </label>
            {project.geometry.validated ? (
              <button
                className="button button-primary w-full"
                onClick={onContinue}
              >
                Passer aux quatre vues
                <ArrowRight size={17} />
              </button>
            ) : (
              <button
                className="button button-outline w-full"
                disabled={
                  !checked ||
                  busy ||
                  saving ||
                  project.geometry.quality?.ready === false
                }
                onClick={onValidate}
              >
                Valider cette forme
                <Check size={17} />
              </button>
            )}
          </div>
        )}
      </aside>
    </div>
  );
}
