import { useEffect, useState } from "react";
import { demoCornerInstructions } from "../lib/demo";
import {
  isCurrentManufacturingReport,
  type CornerPlan,
  type ManufacturingReport,
} from "../lib/api";

export function CornerTreatmentEditor({
  report,
  disabled,
  onSave,
  onDirtyChange,
}: {
  report: ManufacturingReport;
  disabled: boolean;
  onSave: (plan: CornerPlan) => void;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const saved = Object.fromEntries(
    (report.preparation?.corner_operations ?? []).map((operation) => [
      operation.part_id,
      operation.instructions,
    ]),
  );
  const [instructions, setInstructions] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      (report.preparation?.corner_operations ?? []).map((operation) => [
        operation.part_id,
        operation.instructions,
      ]),
    ),
  );
  useEffect(() => () => onDirtyChange(false), [onDirtyChange]);
  if (!isCurrentManufacturingReport(report)) return null;
  const warnings = report.issues.filter(
    (issue) => issue.severity === "warning" && issue.code === "internal_radius",
  );
  if (!warnings.length) return null;
  const complete = warnings.every(
    (issue) => (instructions[issue.part_id]?.trim().length ?? 0) >= 12,
  );
  const dirty = warnings.some(
    (issue) =>
      (instructions[issue.part_id] ?? "") !== (saved[issue.part_id] ?? ""),
  );
  return (
    <section
      className="canvas-panel corner-treatments"
      aria-label="Traitement des angles"
    >
      <h2>Prévoir la finition des angles</h2>
      <p>
        Pour conserver les angles du croquis, prévoyez une reprise manuelle sur
        gabarit après la découpe. Décrivez l’outil et le contrôle pour chaque
        pièce. Pour essayer une autre fraise, modifiez son diamètre puis
        régénérez le dossier.
      </p>
      <button
        className="text-button"
        disabled={disabled}
        onClick={() => {
          const next = Object.fromEntries(
            warnings.map((issue) => [
              issue.part_id,
              demoCornerInstructions(issue.part_id),
            ]),
          );
          setInstructions(next);
          onDirtyChange(
            warnings.some(
              (issue) => next[issue.part_id] !== (saved[issue.part_id] ?? ""),
            ),
          );
        }}
      >
        Préremplir les reprises pour la démo
      </button>
      {warnings.map((issue) => (
        <label key={issue.part_id} htmlFor={`corner-${issue.part_id}`}>
          <span id={`corner-label-${issue.part_id}`}>
            Reprise manuelle · {issue.part_id}
          </span>
          <small id={`corner-detail-${issue.part_id}`}>{issue.message}</small>
          <textarea
            id={`corner-${issue.part_id}`}
            aria-labelledby={`corner-label-${issue.part_id}`}
            aria-describedby={`corner-detail-${issue.part_id}`}
            rows={3}
            maxLength={2000}
            disabled={disabled}
            value={instructions[issue.part_id] ?? ""}
            placeholder="Outil de reprise, gabarit et contrôle du contour…"
            onChange={(event) => {
              const next = {
                ...instructions,
                [issue.part_id]: event.target.value,
              };
              setInstructions(next);
              onDirtyChange(
                warnings.some(
                  (warning) =>
                    (next[warning.part_id] ?? "") !==
                    (saved[warning.part_id] ?? ""),
                ),
              );
            }}
          />
        </label>
      ))}
      <p className="body-note">
        Ces choix concernent cette géométrie et cette fraise. Enregistrez toutes
        les reprises, puis régénérez le dossier pour les inclure dans la notice.
      </p>
      {dirty && (
        <p role="status">
          Reprises modifiées, non enregistrées. Enregistrez-les ou annulez les
          modifications avant de poursuivre.
        </p>
      )}
      <button
        className="button button-outline"
        disabled={!complete || disabled}
        onClick={() =>
          onSave({
            geometry_fingerprint: report.geometry_fingerprint,
            cutting_fingerprint: report.cutting_fingerprint,
            tool_diameter_mm: report.tool_diameter_mm,
            operations: Object.fromEntries(
              warnings.map((issue) => [
                issue.part_id,
                {
                  method: "manual_finish" as const,
                  instructions: instructions[issue.part_id].trim(),
                },
              ]),
            ),
          })
        }
      >
        Enregistrer les reprises prévues
      </button>
      {dirty && (
        <button
          className="button button-outline"
          disabled={disabled}
          onClick={() => {
            setInstructions(saved);
            onDirtyChange(false);
          }}
        >
          Annuler les modifications des reprises
        </button>
      )}
    </section>
  );
}
