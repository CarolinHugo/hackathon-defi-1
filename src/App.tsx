import { useEffect, useRef, useState } from "react";
import { Check, ChevronRight, Plus, Upload, X } from "lucide-react";
import { Sidebar } from "./components/Sidebar";
import { RenderWorkspace } from "./components/RenderWorkspace";
import { SummaryWorkspace } from "./components/SummaryWorkspace";
import { ShapeWorkspace } from "./components/ShapeWorkspace";
import { SketchWorkspace } from "./components/SketchWorkspace";
import { FabricationWorkspace } from "./components/FabricationWorkspace";
import { RenameDialog } from "./components/RenameDialog";
import { useProject } from "./lib/useProject";
import type { FitProposal } from "./lib/api";
import type { Stage } from "./data";
import { projectFilename, downloadArchive } from "./lib/export";

interface Notice {
  text: string;
  error?: boolean;
}
const stageDescriptions = {
  sketch: "Choisissez le croquis qui guidera votre projet.",
  renders: "Explorez les matières. Gardez votre intention.",
  fabrication: "De l’intention aux pièces à fabriquer.",
  summary: "Votre projet, du croquis au dossier de production.",
};

export default function App() {
  const [notice, setNotice] = useState<Notice | null>(null);
  const data = useProject((text) => setNotice({ text, error: true }));
  const { project, patch } = data;
  const [renameOpen, setRenameOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [shapeOpen, setShapeOpen] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [fabricationDirty, setFabricationDirty] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (!fabricationDirty) return;
    const preventLeaving = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", preventLeaving);
    return () => window.removeEventListener("beforeunload", preventLeaving);
  }, [fabricationDirty]);

  const leaveFabrication = (run: () => void) => {
    if (fabricationDirty)
      setNotice({
        text: "Enregistrez ou annulez les modifications des reprises avant de quitter la fabrication.",
        error: true,
      });
    else run();
  };
  const navigate = (stage: Stage) =>
    leaveFabrication(() => void patch({ stage }));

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
        onStageChange={navigate}
        onImport={() => leaveFabrication(() => fileInput.current?.click())}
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
              disabled={busy || data.saving || fabricationDirty}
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
              disabled={busy || data.saving || fabricationDirty}
              onClick={() => void action(data.create)}
            >
              <Plus size={19} />
            </button>
            <button
              className="button button-outline export-button"
              disabled={busy || data.saving}
              onClick={() => navigate("summary")}
            >
              <Upload size={18} />
              <span>Voir la synthèse</span>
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
              key={`${project.clean_validation.asset.id}:${data.draftVersion}`}
              project={project}
              busy={busy}
              saving={data.saving}
              onPropose={() => void action(() => data.generate("trace"))}
              onSaveDraft={(geometry_draft) => void patch({ geometry_draft })}
              onFit={(spec) =>
                data.query<FitProposal>("/geometry/fit", { spec })
              }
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
                onValidateScene={(job_id) =>
                  void action(
                    () => data.perform("/scene/validate", { job_id }),
                    "Mise en situation retenue.",
                  )
                }
                onContinue={() => void patch({ stage: "fabrication" })}
                onShowSketch={() => void patch({ stage: "sketch" })}
              />
            )
          )}
          {project.stage === "summary" && (
            <SummaryWorkspace
              project={project}
              busy={busy || data.saving}
              onStage={(stage) => void patch({ stage })}
              onPackage={() =>
                void action(() =>
                  downloadArchive(
                    `/api/projects/${project.id}/package?expected_production_id=${project.production!.id}`,
                    `${projectFilename(project.name)}-production.zip`,
                  ),
                )
              }
            />
          )}
          {project.stage === "fabrication" && (
            <FabricationWorkspace
              key={project.id}
              project={project}
              busy={busy}
              saving={data.saving}
              onDraftChange={setFabricationDirty}
              onSettings={(production_settings) =>
                void patch({ production_settings })
              }
              onGenerate={() =>
                void action(() => {
                  const settings = project.production_settings!;
                  return data.perform("/production", {
                    parameters: {
                      ...settings,
                      bending: "laminated",
                      ...Object.fromEntries(
                        [
                          "stock_width",
                          "stock_height",
                          "tool_diameter",
                          "gap",
                          "plies",
                        ].map((k) => [
                          k,
                          Number(settings[k as keyof typeof settings]),
                        ]),
                      ),
                    },
                  });
                }, "Pièces et plan du meuble préparés.")
              }
              onValidate={() =>
                void action(
                  () =>
                    data.perform("/production/validate", {
                      production_id: project.production!.id,
                    }),
                  "Dossier de production retenu.",
                )
              }
              onSummary={() => navigate("summary")}
              onRenders={() => void patch({ stage: "renders" })}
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
