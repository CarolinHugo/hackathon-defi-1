import { useEffect, useRef, useState } from "react";
import { Check, ChevronRight, Plus, Upload, X } from "lucide-react";
import { Sidebar } from "./components/Sidebar";
import { RenderWorkspace } from "./components/RenderWorkspace";
import { ShapeWorkspace } from "./components/ShapeWorkspace";
import { SketchWorkspace } from "./components/SketchWorkspace";
import { FabricationWorkspace } from "./components/FabricationWorkspace";
import { RenameDialog } from "./components/RenameDialog";
import { useProject } from "./lib/useProject";
import { projectFilename, downloadArchive } from "./lib/export";

interface Notice {
  text: string;
  error?: boolean;
}
const stageDescriptions = {
  sketch: "Choisissez le croquis qui guidera votre projet.",
  renders: "Explorez les matières. Gardez votre intention.",
  fabrication: "De l’intention aux pièces à fabriquer.",
};

export default function App() {
  const [notice, setNotice] = useState<Notice | null>(null);
  const data = useProject((text) => setNotice({ text, error: true }));
  const { project, patch } = data;
  const [renameOpen, setRenameOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [shapeOpen, setShapeOpen] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(null), 6500);
    return () => clearTimeout(timer);
  }, [notice]);

  const hasActiveJobs =
    project?.jobs?.some(
      (job) => job.status === "queued" || job.status === "running",
    ) ?? false;
  useEffect(() => {
    if (!hasActiveJobs) return;
    const timer = window.setInterval(() => {
      void data.refresh().catch(() => {});
    }, 1000);
    return () => clearInterval(timer);
  }, [hasActiveJobs, project?.id]);

  async function action(run: () => Promise<unknown>, success?: string) {
    setBusy(true);
    try {
      await run();
      if (success) setNotice({ text: success });
    } catch (error) {
      setNotice({
        text: error instanceof Error ? error.message : "L’opération a échoué.",
        error: true,
      });
    } finally {
      setBusy(false);
    }
  }

  if (data.loading || !project)
    return (
      <main className="connection-screen">
        <h1>sketch2cnc</h1>
        <p>
          {data.loading ? "Ouverture de votre atelier local…" : data.failure}
        </p>
        {!data.loading && (
          <>
            <p>
              Lancez le serveur avec <code>pnpm api</code>, puis réessayez.
            </p>
            <button
              className="button button-primary"
              onClick={() => void data.retry()}
            >
              Réessayer
            </button>
          </>
        )}
      </main>
    );

  const sketch = project.sketch ?? {
    url: "/assets/atto-sketch.jpg",
    name: "Aucun croquis importé",
  };

  return (
    <div className="app-shell">
      <a className="skip-link" href="#workspace">
        Aller à l’atelier
      </a>
      <Sidebar
        projectName={project.name}
        stage={project.stage}
        sketch={sketch}
        renderValidated={Boolean(project.validated_variant_id)}
        sketchValidated={Boolean(project.clean_validation)}
        onStageChange={(stage) => void patch({ stage })}
        onImport={() => fileInput.current?.click()}
        onRename={() => setRenameOpen(true)}
      />
      <main className="main-shell" id="workspace">
        <header className="topbar">
          <div className="breadcrumb">
            <label className="sr-only" htmlFor="project-select">
              Projet actif
            </label>
            <select
              id="project-select"
              value={project.id}
              disabled={busy || data.saving}
              onChange={(e) => void action(() => data.select(e.target.value))}
            >
              {data.projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <ChevronRight size={14} />
            <span className="save-status" role="status">
              {data.saving ? "Sauvegarde…" : "Enregistré en local"}
            </span>
          </div>
          <div className="topbar-actions">
            <button
              className="icon-button"
              aria-label="Nouveau projet"
              disabled={busy || data.saving}
              onClick={() => void action(data.create)}
            >
              <Plus size={19} />
            </button>
            <button
              className="button button-outline export-button"
              disabled={!project.validated_variant_id || busy || data.saving}
              onClick={() =>
                void action(() =>
                  downloadArchive(
                    `/api/projects/${project.id}/export?expected_job_id=${project.validated_variant_id}`,
                    `${projectFilename(project.name)}-selection.zip`,
                  ),
                )
              }
            >
              <Upload size={18} />
              <span>Exporter la sélection</span>
            </button>
          </div>
        </header>
        <div className="workspace-page">
          <div className="page-heading">
            <h1>{project.name}</h1>
            <p>{stageDescriptions[project.stage]}</p>
          </div>
          {project.stage === "sketch" && (
            <SketchWorkspace
              key={project.original?.id ?? project.id}
              project={project}
              busy={busy || data.saving}
              onImport={() => fileInput.current?.click()}
              onDrop={(file) =>
                void action(
                  () => data.upload(file),
                  "Croquis enregistré en local.",
                )
              }
              onRectify={(corners) =>
                void action(
                  () => data.perform("/rectify", { corners }),
                  "Perspective corrigée, original conservé.",
                )
              }
              onGenerate={() => void action(() => data.generate("clean"))}
              onIntentionChange={(drawing_intention) =>
                void patch({ drawing_intention })
              }
              onValidateDrawing={(job_id, asset_id) =>
                void action(
                  () => data.perform("/drawing/validate", { job_id, asset_id }),
                  "Croquis propre validé pour la suite.",
                )
              }
              onCrop={(crop) =>
                void action(
                  () => data.perform("/crop", crop),
                  "Cadrage enregistré.",
                )
              }
              onContinue={() => void patch({ stage: "renders" })}
            />
          )}
          {project.stage === "renders" &&
          project.clean_validation &&
          (shapeOpen || !project.geometry?.validated) ? (
            <ShapeWorkspace
              key={project.clean_validation.asset.id}
              project={project}
              busy={busy}
              saving={data.saving}
              onPropose={() => void action(() => data.generate("trace"))}
              onSaveDraft={(geometry_draft) => void patch({ geometry_draft })}
              onBuild={(spec) =>
                void action(
                  () => data.perform("/geometry", { spec }),
                  "Forme calculée à partir des tracés.",
                )
              }
              onValidate={() =>
                void action(
                  () =>
                    data.perform("/geometry/validate", {
                      geometry_id: project.geometry!.id,
                    }),
                  "Forme validée pour les vues et la fabrication.",
                )
              }
              onContinue={() => setShapeOpen(false)}
              onSketch={() => void patch({ stage: "sketch" })}
            />
          ) : (
            project.stage === "renders" && (
              <RenderWorkspace
                project={project}
                busy={busy || data.saving}
                selectedId={selectedId}
                onSelect={setSelectedId}
                onEditGeometry={() => setShapeOpen(true)}
                onSettings={(settings) => void patch({ settings })}
                onGenerate={(kind) =>
                  void action(async () => {
                    const job = await data.generate(kind);
                    if (kind !== "analysis") setSelectedId(job.id);
                  })
                }
                onValidate={(job_id) =>
                  void action(
                    () => data.perform("/validate", { job_id }),
                    "Rendu validé et conservé dans le projet.",
                  )
                }
                onContinue={() => void patch({ stage: "fabrication" })}
                onShowSketch={() => void patch({ stage: "sketch" })}
              />
            )
          )}
          {project.stage === "fabrication" && (
            <FabricationWorkspace
              key={project.id}
              project={project}
              busy={busy}
              saving={data.saving}
              onExport={() =>
                void action(() =>
                  downloadArchive(
                    `/api/projects/${project.id}/cad/export?expected_cad_id=${project.cad!.id}`,
                    `${projectFilename(project.name)}-fabrication.zip`,
                  ),
                )
              }
              onDimensionsChange={(dimensions) => void patch({ dimensions })}
              onGenerate={(confirmed_template) =>
                void action(() => {
                  const parameters = Object.fromEntries(
                    Object.entries(project.dimensions).map(([key, value]) => [
                      key,
                      key === "assembly" ? value : Number(value),
                    ]),
                  );
                  return data.perform("/cad", {
                    confirmed_template,
                    parameters: { template: "panel-chair-v1", ...parameters },
                  });
                }, "Modèle et contours générés à partir de vos paramètres.")
              }
              onValidate={() =>
                void action(
                  () =>
                    data.perform("/cad/validate", { cad_id: project.cad!.id }),
                  "Modèle et pièces retenus.",
                )
              }
            />
          )}
        </div>
      </main>
      <input
        className="sr-only"
        tabIndex={-1}
        aria-label="Fichier du croquis"
        type="file"
        accept="image/jpeg,image/png,image/webp"
        ref={fileInput}
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file)
            void action(
              () => data.upload(file),
              "Croquis enregistré en local.",
            );
          e.target.value = "";
        }}
      />
      {renameOpen && (
        <RenameDialog
          name={project.name}
          onClose={() => setRenameOpen(false)}
          onSave={(name) => {
            void patch({ name });
            setRenameOpen(false);
          }}
        />
      )}
      {notice && (
        <div
          className={`notice ${notice.error ? "is-error" : ""}`}
          role={notice.error ? "alert" : "status"}
        >
          {notice.error ? <X size={17} /> : <Check size={17} />}
          <span>{notice.text}</span>
          <button
            className="icon-button"
            aria-label="Fermer le message"
            onClick={() => setNotice(null)}
          >
            <X size={15} />
          </button>
        </div>
      )}
    </div>
  );
}
