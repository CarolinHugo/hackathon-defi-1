import { useState } from "react";
import {
  isCurrentManufacturingReport,
  type CornerPlan,
  type ManufacturingReport,
} from "../lib/api";

export function CornerTreatmentEditor({
  report,
  disabled,
  onSave,
}: {
  report: ManufacturingReport;
  disabled: boolean;
  onSave: (plan: CornerPlan) => void;
}) {
  const [instructions, setInstructions] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      (report.preparation?.corner_operations ?? []).map((operation) => [
        operation.part_id,
        operation.instructions,
      ]),
    ),
  );
  if (!isCurrentManufacturingReport(report)) return null;
  const warnings = report.issues.filter(
    (issue) => issue.severity === "warning" && issue.code === "internal_radius",
  );
  if (!warnings.length) return null;
  const complete = warnings.every(
    (issue) => (instructions[issue.part_id]?.trim().length ?? 0) >= 12,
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
            onChange={(event) =>
              setInstructions({
                ...instructions,
                [issue.part_id]: event.target.value,
              })
            }
          />
        </label>
      ))}
      <p className="body-note">
        Ces choix concernent cette géométrie et cette fraise. Enregistrez toutes
        les reprises, puis régénérez le dossier pour les inclure dans la notice.
      </p>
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
    </section>
  );
}
