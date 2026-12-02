import { lazy, Suspense, useState } from "react";
import { ArrowRight, Check, LoaderCircle, PencilRuler } from "lucide-react";
import { TraceEditor, emptyTraces, traceGroups } from "./TraceEditor";
import type {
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
    setChecked(false);
    setTraces(value);
    if (source)
      onSaveDraft({ source_asset_id: source.id, traces: value, dimensions });
  }
  function updateDimensions(value: typeof dimensions) {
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
          <TraceEditor
            source={source}
            traces={traces}
            onChange={updateTraces}
            disabled={busy}
          />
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
          Lisez les contours proposés sur le croquis, puis ajustez les points et
          vos dimensions. Les quatre vues utiliseront cette même forme.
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
                disabled={!checked || busy || saving}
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
