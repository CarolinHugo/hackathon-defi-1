import { Check, CircleAlert } from "lucide-react";
import type { GeometryQuality as Quality } from "../lib/api";
const labels: Record<string, string> = {
  width: "Largeur",
  depth: "Profondeur",
  height: "Hauteur",
  seat_height: "Hauteur d’assise",
};
export function GeometryQuality({
  value,
  url,
}: {
  value: Quality;
  url?: string;
}) {
  return (
    <section className="geometry-quality" aria-label="Contrôles du modèle">
      <div className="quality-heading">
        {value.ready ? <Check size={17} /> : <CircleAlert size={17} />}
        <h3>
          {value.ready
            ? "Contrôles géométriques cohérents"
            : "Points à corriger avant validation"}
        </h3>
      </div>
      <table>
        <caption>Dimensions choisies et dimensions calculées</caption>
        <thead>
          <tr>
            <th>Dimension</th>
            <th>Choisie</th>
            <th>Modèle</th>
          </tr>
        </thead>
        <tbody>
          {value.dimensions.map((d) => (
            <tr key={d.key} className={d.pass ? "" : "quality-failed"}>
              <th scope="row">{labels[d.key] ?? d.key}</th>
              <td>{d.requested_mm.toLocaleString("fr-FR")} mm</td>
              <td>
                {d.actual_mm.toLocaleString("fr-FR", {
                  maximumFractionDigits: 1,
                })}{" "}
                mm{!d.pass && <span> · écart {d.error_mm.toFixed(1)} mm</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <ul className="quality-contacts">
        {value.contacts.map((contact) => (
          <li
            key={contact.part}
            className={contact.pass ? "" : "quality-failed"}
          >
            {contact.pass ? <Check size={14} /> : <CircleAlert size={14} />}
            <span>
              {contact.part === "frame-left" ? "Flanc gauche" : "Flanc droit"} ·{" "}
              {contact.gap_mm === null
                ? "aucun appui trouvé"
                : contact.overlap_mm2 > 0.5
                  ? "collision avec la coque"
                  : `écart d’appui ${contact.gap_mm.toLocaleString("fr-FR", { maximumFractionDigits: 2 })} mm`}
            </span>
          </li>
        ))}
      </ul>
      <p>
        {value.closed_parts}/{value.part_count} volumes fermés ·{" "}
        {value.opening_count} ouverture{value.opening_count > 1 ? "s" : ""} dans
        la coque.
      </p>
      <p className="body-note">
        Ces contrôles portent sur la géométrie. Comparez toujours la forme au
        croquis ; les fixations et la résistance restent à vérifier en atelier.
      </p>
      {url && (
        <a href={url} download="controles-modele.json">
          Télécharger les contrôles en JSON
        </a>
      )}
    </section>
  );
}
