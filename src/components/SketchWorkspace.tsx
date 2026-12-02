import { useState } from "react";
import { ArrowRight, FileImage, ImageUp, ScanLine } from "lucide-react";
import type { Sketch } from "../data";

interface SketchWorkspaceProps {
  sketch: Sketch;
  onImport: () => void;
  onContinue: () => void;
  onDrop: (file: File) => void;
}

export function SketchWorkspace({
  sketch,
  onImport,
  onContinue,
  onDrop,
}: SketchWorkspaceProps) {
  const [showReference, setShowReference] = useState(false);
  const [dragging, setDragging] = useState(false);

  return (
    <div className="workbench">
      <section
        className={`canvas-panel sketch-panel ${dragging ? "is-dragging" : ""}`}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          const file = event.dataTransfer.files[0];
          if (file) {
            setShowReference(false);
            onDrop(file);
          }
        }}
      >
        <div className="canvas-toolbar sketch-toolbar">
          <span className="flex items-center gap-2">
            <ScanLine size={17} strokeWidth={1.6} />
            {showReference ? "Référence retravaillée" : "Croquis original"}
          </span>
          <button
            className="icon-button"
            onClick={onImport}
            aria-label="Importer un nouveau croquis"
          >
            <ImageUp size={19} strokeWidth={1.6} />
          </button>
        </div>
        <figure className="sketch-canvas">
          <img
            src={
              showReference ? "/assets/atto-sketch-variation.jpg" : sketch.url
            }
            alt={
              showReference
                ? "Exemple de croquis Atto retravaillé par le designer"
                : "Croquis original importé dans le projet"
            }
          />
          <figcaption>
            {showReference ? "Référence designer · Anthony" : sketch.name}
          </figcaption>
          {dragging && (
            <div className="drop-overlay">
              <ImageUp size={32} />
              Déposez votre croquis ici
            </div>
          )}
        </figure>
      </section>

      <aside className="inspector">
        <h2>Votre point de départ</h2>
        <div className="file-description">
          <FileImage size={20} strokeWidth={1.6} />
          <span>{sketch.name}</span>
        </div>
        <p className="body-note">
          Un dessin à main levée suffit pour commencer. Gardez ses vues et ses
          proportions comme référence.
        </p>
        <button className="button button-outline w-full" onClick={onImport}>
          <ImageUp size={17} />
          Importer un croquis
        </button>
        <section className="sketch-reference-section">
          <h3>Le travail du designer</h3>
          <p className="body-note">
            Comparez le croquis de départ à une référence retravaillée de la
            chaise Atto.
          </p>
          <button
            className="text-button"
            onClick={() => setShowReference((value) => !value)}
          >
            {showReference
              ? "Revenir à mon croquis"
              : "Voir la référence retravaillée"}
            <ArrowRight size={16} />
          </button>
        </section>
        <div className="inspector-actions">
          <button className="button button-primary w-full" onClick={onContinue}>
            Passer aux rendus
            <ArrowRight size={19} />
          </button>
        </div>
      </aside>
    </div>
  );
}
