import { Check, Folder, ImageUp, Pencil } from "lucide-react";
import type { Sketch, Stage } from "../data";

interface SidebarProps {
  projectName: string;
  stage: Stage;
  sketch: Sketch;
  renderValidated: boolean;
  sketchValidated?: boolean;
  onStageChange: (stage: Stage) => void;
  onImport: () => void;
  onRename: () => void;
}

const steps: { id: Stage; label: string }[] = [
  { id: "sketch", label: "Croquis" },
  { id: "renders", label: "Rendus" },
  { id: "fabrication", label: "3D & fabrication" },
  { id: "summary", label: "Synthèse" },
];

export function Sidebar({
  projectName,
  stage,
  sketch,
  renderValidated,
  sketchValidated = false,
  onStageChange,
  onImport,
  onRename,
}: SidebarProps) {
  return (
    <aside className="sidebar">
      <div className="sidebar-heading">
        <a
          className="wordmark"
          href="#"
          aria-label="Sketch2CNC, atelier du designer"
          onClick={(event) => {
            event.preventDefault();
            onStageChange("renders");
          }}
        >
          sketch2cnc
        </a>
        <button
          className="project-button"
          onClick={onRename}
          title="Renommer le projet"
        >
          <Folder size={18} strokeWidth={1.6} />
          <span>{projectName}</span>
          <Pencil size={14} strokeWidth={1.6} />
        </button>
      </div>

      <nav className="workflow-nav" aria-label="Étapes du projet">
        {steps.map((step) => {
          const completed =
            (step.id === "sketch" && sketchValidated) ||
            (step.id === "renders" && renderValidated);
          return (
            <button
              key={step.id}
              className={`workflow-step ${stage === step.id ? "is-active" : ""}`}
              aria-current={stage === step.id ? "step" : undefined}
              onClick={() => onStageChange(step.id)}
            >
              <span
                className={`step-indicator ${completed ? "is-completed" : ""}`}
                aria-hidden="true"
              >
                {completed && <Check size={12} strokeWidth={2} />}
              </span>
              <span>{step.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="sidebar-sketch">
        <button
          className="source-thumbnail"
          onClick={() => onStageChange("sketch")}
          aria-label="Voir le croquis original"
        >
          <img src={sketch.url} alt="Croquis de départ du projet" />
        </button>
        <button className="button button-outline w-full" onClick={onImport}>
          <ImageUp size={17} strokeWidth={1.6} />
          Changer le croquis
        </button>
      </div>

      <div className="sidebar-status">
        <span className="status-dot" />
        Atelier local
      </div>
    </aside>
  );
}
