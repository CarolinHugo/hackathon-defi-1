import type { WorkshopPlan } from "../lib/api";

const fields = [
  ["fasteners", "Fixations : références, dimensions et quantités"],
  ["fastener_positions", "Positions des fixations et repères du gabarit"],
  ["drilling", "Perçages : diamètres, profondeurs et repères"],
  ["mold", "Moule et contrôle du rayon de cintrage"],
  ["adhesive", "Colle et référence de sa fiche technique"],
  ["clamping", "Serrage, cales et ordre de mise en pression"],
  ["grain", "Sens du fil des plis et des flancs"],
] as const;

export function WorkshopChoices({
  value,
  disabled,
  onChange,
}: {
  value: WorkshopPlan;
  disabled: boolean;
  onChange: (value: WorkshopPlan) => void;
}) {
  return (
    <details className="workshop-choices" open>
      <summary>Préparer le montage en atelier</summary>
      <p className="body-note">
        Renseignez vos choix et les références de vos gabarits. Ils seront
        repris dans la notice. Les perçages décrits ici restent à reporter sur
        gabarit.
      </p>
      {fields.map(([key, label]) => (
        <label key={key} htmlFor={`workshop-${key}`}>
          <span>{label}</span>
          <textarea
            id={`workshop-${key}`}
            rows={3}
            maxLength={2000}
            value={value[key] ?? ""}
            disabled={disabled}
            placeholder="Votre choix d’atelier…"
            onChange={(event) =>
              onChange({
                ...value,
                [key]: event.target.value,
                example: value.example ?? false,
              })
            }
          />
        </label>
      ))}
      <label htmlFor="workshop-cure-hours">
        <span>Durée de maintien selon la fiche de la colle (h)</span>
        <span className="dimension-input">
          <input
            id="workshop-cure-hours"
            type="number"
            min="0.01"
            max="10000"
            step="any"
            value={value.cure_hours ?? ""}
            disabled={disabled}
            placeholder="À choisir"
            onChange={(event) =>
              onChange({
                ...value,
                cure_hours: event.target.value
                  ? Number(event.target.value)
                  : undefined,
                example: value.example ?? false,
              })
            }
          />
          <span>h</span>
        </span>
      </label>
    </details>
  );
}
