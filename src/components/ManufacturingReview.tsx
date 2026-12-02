import { AlertTriangle, Check, Download } from "lucide-react";
import type { ProductionResult } from "../lib/api";

const number = (value: number) =>
  value.toLocaleString("fr-FR", { maximumFractionDigits: 2 });
const partName = (name: string) =>
  name.startsWith("shell-ply-")
    ? `Pli de coque ${name.split("-").at(-1)}`
    : name === "frame-left"
      ? "Flanc gauche"
      : name === "frame-right"
        ? "Flanc droit"
        : name;

export function ManufacturingReview({
  production,
}: {
  production: ProductionResult;
}) {
  const report =
    production.metadata?.manufacturing?.version === 2
      ? production.metadata.manufacturing
      : undefined;
  return (
    <section
      className="canvas-panel manufacturing-review"
      aria-label="Contrôles de découpe"
    >
      <h2>Bilan de découpe</h2>
      {report ? (
        <>
          <p
            className={
              report.ready
                ? "manufacturing-status"
                : "manufacturing-status quality-failed"
            }
          >
            {report.ready ? <Check size={18} /> : <AlertTriangle size={18} />}
            {report.ready
              ? "Aucun point bloquant détecté"
              : "Points bloquants à corriger"}
          </p>
          <p>
            {report.parts_count} pièces · fraise{" "}
            {number(report.tool_diameter_mm)} mm · espace choisi{" "}
            {number(report.gap_mm)} mm.
          </p>
          {report.issues.length > 0 && (
            <ul className="manufacturing-issues">
              {report.issues.map((issue, index) => (
                <li
                  key={`${issue.part_id}-${issue.code}-${index}`}
                  className={
                    issue.severity === "blocker" ? "quality-failed" : ""
                  }
                >
                  <AlertTriangle size={15} />
                  <span>
                    <strong>
                      {issue.severity === "blocker"
                        ? "À corriger"
                        : "À contrôler"}
                    </strong>{" "}
                    · {issue.message}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <div className="stock-summary">
            {report.sheets.map((sheet) => (
              <p key={sheet.thickness_mm}>
                Panneau {number(sheet.thickness_mm)} mm · {sheet.parts_count}{" "}
                pièces · {number(sheet.utilization_percent)} % de surface
                utilisée
                {sheet.min_clearance_mm !== null
                  ? ` · écart minimal ${number(sheet.min_clearance_mm)} mm`
                  : ""}
                .
              </p>
            ))}
          </div>
          <div className="table-scroll">
            <table className="cut-list">
              <caption>Nomenclature des pièces</caption>
              <thead>
                <tr>
                  <th>Repère</th>
                  <th>Pièce</th>
                  <th>Épaisseur</th>
                  <th>Largeur</th>
                  <th>Longueur</th>
                  <th>Ouvertures</th>
                </tr>
              </thead>
              <tbody>
                {report.parts.map((part) => (
                  <tr key={part.part_id}>
                    <th scope="row">{part.part_id}</th>
                    <td>{partName(part.name)}</td>
                    <td>{number(part.thickness_mm)} mm</td>
                    <td>{number(part.width_mm)} mm</td>
                    <td>{number(part.height_mm)} mm</td>
                    <td>{part.holes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="body-note">
            Les rayons sont estimés avec une fraise circulaire. Contrôlez les
            parcours en FAO, le sens du fil, les attaches et le montage avant
            découpe. Les repères du calque LABELS servent à identifier les
            pièces.
          </p>
        </>
      ) : (
        <p className="body-note">
          Régénérez le dossier pour obtenir les contrôles de découpe et la
          nomenclature.
        </p>
      )}
      <div className="manufacturing-downloads">
        {production.urls["technical-plan.pdf"] && (
          <a
            className="button button-outline"
            href={production.urls["technical-plan.pdf"]}
            download="technical-plan.pdf"
          >
            <Download size={16} />
            Télécharger le plan PDF
          </a>
        )}
        {production.urls["cut-list.csv"] && (
          <a
            className="button button-outline"
            href={production.urls["cut-list.csv"]}
            download="cut-list.csv"
          >
            Nomenclature CSV
          </a>
        )}
        {production.urls["manufacturing-report.json"] && (
          <a
            className="button button-outline"
            href={production.urls["manufacturing-report.json"]}
            download="manufacturing-report.json"
          >
            Bilan JSON
          </a>
        )}
      </div>
      <div className="vector-downloads">
        {production.files
          .filter(
            (file) =>
              /^cutting-.*\.(svg|dxf)$/.test(file) &&
              !file.includes("-preview"),
          )
          .map((file) => (
            <a key={file} href={production.urls[file]} download={file}>
              {file.endsWith(".dxf") ? "DXF" : "SVG"} · panneau{" "}
              {file
                .replace("cutting-", "")
                .replace(/\.(svg|dxf)$/, "")
                .replace("mm", " mm")}
            </a>
          ))}
      </div>
    </section>
  );
}
