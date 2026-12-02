import { useEffect, useRef, useState } from "react";
import { Check, ChevronRight, Upload, X } from "lucide-react";
import { Sidebar } from "./components/Sidebar";
import { RenderWorkspace } from "./components/RenderWorkspace";
import { SketchWorkspace } from "./components/SketchWorkspace";
import { FabricationWorkspace } from "./components/FabricationWorkspace";
import { RenameDialog } from "./components/RenameDialog";
import { finishes, initialIntention, originalSketch } from "./data";
import type { Dimensions, FinishId, Sketch, Stage, ViewMode } from "./data";
import {
  dimensionParameters,
  downloadBlob,
  exportSelection,
  projectFilename,
} from "./lib/export";

interface Notice {
  text: string;
  error?: boolean;
}

const stageDescriptions: Record<Stage, string> = {
  sketch: "Choisissez le croquis qui guidera votre projet.",
  renders: "Explorez les matières. Gardez votre intention.",
  fabrication: "De l’intention aux pièces à fabriquer.",
};

export default function App() {
  const [projectName, setProjectName] = useState("Chaise Atto");
  const [stage, setStage] = useState<Stage>("renders");
  const [finishId, setFinishId] = useState<FinishId>("blue");
  const [view, setView] = useState<ViewMode>("studio");
  const [intention, setIntention] = useState(initialIntention);
  const [validatedFinish, setValidatedFinish] = useState<FinishId | null>(null);
  const [sketch, setSketch] = useState<Sketch>(originalSketch);
  const [dimensions, setDimensions] = useState<Dimensions>({
    height: "",
    width: "",
    depth: "",
    thickness: "",
  });
  const [renameOpen, setRenameOpen] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const importSequence = useRef(0);
  const finish = finishes.find((item) => item.id === finishId)!;
  const validated = validatedFinish === finishId;

  useEffect(() => {
    if (!notice) return;
    const timeout = window.setTimeout(() => setNotice(null), 5500);
    return () => window.clearTimeout(timeout);
  }, [notice]);

  useEffect(
    () => () => {
      if (sketch.url.startsWith("blob:")) URL.revokeObjectURL(sketch.url);
    },
    [sketch.url],
  );

  async function importSketch(file: File) {
    const sequence = ++importSequence.current;
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
      setNotice({
        text: "Choisissez une image JPG, PNG ou WebP.",
        error: true,
      });
      return;
    }
    const url = URL.createObjectURL(file);
    try {
      const image = new Image();
      image.src = url;
      await image.decode();
      if (sequence !== importSequence.current) {
        URL.revokeObjectURL(url);
        return;
      }
      setSketch({ url, name: file.name, file });
      setValidatedFinish(null);
      setDimensions({ height: "", width: "", depth: "", thickness: "" });
      setStage("sketch");
      setNotice({ text: "Votre croquis est prêt à être exploré." });
    } catch {
      URL.revokeObjectURL(url);
      setNotice({
        text: "Cette image ne peut pas être ouverte. Essayez un autre fichier.",
        error: true,
      });
    }
  }

  function changeFinish(id: FinishId) {
    setFinishId(id);
    setView("studio");
    setValidatedFinish(null);
  }

  async function handleExport() {
    setExporting(true);
    try {
      await exportSelection({
        projectName,
        finish,
        sketch,
        intention,
        view,
        validated,
        dimensions,
      });
      setNotice({ text: "Votre sélection et le croquis sont exportés." });
    } catch (error) {
      setNotice({
        text:
          error instanceof Error
            ? error.message
            : "L’export a échoué. Réessayez.",
        error: true,
      });
    } finally {
      setExporting(false);
    }
  }

  function exportDimensions() {
    const data = {
      projet: projectName,
      statut: "Paramètres à valider avec le designer",
      ...dimensionParameters(dimensions),
    };
    downloadBlob(
      new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
      `${projectFilename(projectName)}-parametres.json`,
    );
    setNotice({ text: "Les paramètres de fabrication sont exportés." });
  }

  return (
    <div className="app-shell">
      <a className="skip-link" href="#workspace">
        Aller à l’atelier
      </a>
      <Sidebar
        projectName={projectName}
        stage={stage}
        sketch={sketch}
        renderValidated={validatedFinish !== null}
        onStageChange={setStage}
        onImport={() => fileInput.current?.click()}
        onRename={() => setRenameOpen(true)}
      />

      <main className="main-shell" id="workspace">
        <header className="topbar">
          <div className="breadcrumb">
            <span>Projets</span>
            <ChevronRight size={14} strokeWidth={1.6} />
            <strong>{projectName}</strong>
          </div>
          <button
            className="button button-outline export-button"
            onClick={handleExport}
            disabled={exporting}
          >
            <Upload size={18} strokeWidth={1.6} />
            <span>{exporting ? "Préparation…" : "Exporter la sélection"}</span>
          </button>
        </header>

        <div className="workspace-page">
          <div className="page-heading">
            <h1>{projectName}</h1>
            <p>{stageDescriptions[stage]}</p>
          </div>

          {stage === "renders" && (
            <RenderWorkspace
              finish={finish}
              intention={intention}
              view={view}
              validated={validated}
              onFinishChange={changeFinish}
              onIntentionChange={(value) => {
                setIntention(value);
                setValidatedFinish(null);
              }}
              onViewChange={setView}
              onValidate={() => {
                setValidatedFinish(finishId);
                setNotice({
                  text: `${finish.name} est retenu pour la suite du projet.`,
                });
              }}
              onContinue={() => setStage("fabrication")}
              onShowSketch={() => setStage("sketch")}
            />
          )}
          {stage === "sketch" && (
            <SketchWorkspace
              key={sketch.url}
              sketch={sketch}
              onImport={() => fileInput.current?.click()}
              onContinue={() => setStage("renders")}
              onDrop={importSketch}
            />
          )}
          {stage === "fabrication" && (
            <FabricationWorkspace
              dimensions={dimensions}
              onDimensionsChange={setDimensions}
              onExport={exportDimensions}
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
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) void importSketch(file);
          event.target.value = "";
        }}
      />

      {renameOpen && (
        <RenameDialog
          name={projectName}
          onClose={() => setRenameOpen(false)}
          onSave={(name) => {
            setProjectName(name);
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
