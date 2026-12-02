import woods from "../../shared/materials.json";
import type { Material } from "../lib/api";

export const defaultMaterial: Material = {
  wood: "oak",
  finish: "oiled",
  color: "#c4a06b",
  roughness: 0.42,
  grain_scale: 1,
};
export function materialLabel(material?: Material) {
  if (!material) return "";
  return `${woods.find((wood) => wood.id === material.wood)?.name ?? material.wood} · ${{ natural: "brut", oiled: "huilé", painted: "peint" }[material.finish]}`;
}
export function MaterialPicker({
  value,
  onChange,
}: {
  value?: Material;
  onChange: (value: Material) => void;
}) {
  const material = value ?? defaultMaterial;
  return (
    <section className="material-picker">
      <h3>Bois & surface</h3>
      <label className="select-field" htmlFor="wood">
        Essence ou panneau
        <select
          id="wood"
          value={material.wood}
          onChange={(e) => onChange({ ...material, wood: e.target.value })}
        >
          {woods.map((wood) => (
            <option key={wood.id} value={wood.id}>
              {wood.name}
            </option>
          ))}
        </select>
      </label>
      <label className="select-field" htmlFor="surface-finish">
        Traitement
        <select
          id="surface-finish"
          value={material.finish}
          onChange={(e) =>
            onChange({
              ...material,
              finish: e.target.value as Material["finish"],
            })
          }
        >
          <option value="natural">Bois brut</option>
          <option value="oiled">Bois huilé</option>
          <option value="painted">Bois peint</option>
        </select>
      </label>
      {material.finish === "painted" && (
        <label className="color-field" htmlFor="paint-color">
          Couleur personnalisée
          <input
            id="paint-color"
            type="color"
            value={material.color}
            onChange={(e) => onChange({ ...material, color: e.target.value })}
          />
          <span>{material.color}</span>
        </label>
      )}
      <label className="range-field">
        <span>
          Surface{" "}
          <small>
            {material.roughness > 0.5
              ? "Mate"
              : material.roughness > 0.25
                ? "Satinée"
                : "Brillante"}
          </small>
        </span>
        <input
          aria-label="Rugosité de la matière"
          type="range"
          min=".05"
          max=".95"
          step=".05"
          value={material.roughness}
          onChange={(e) =>
            onChange({ ...material, roughness: Number(e.target.value) })
          }
        />
      </label>
      <label className="range-field">
        <span>
          Échelle du veinage <small>{material.grain_scale.toFixed(1)}</small>
        </span>
        <input
          aria-label="Échelle du veinage"
          type="range"
          min=".2"
          max="5"
          step=".1"
          value={material.grain_scale}
          onChange={(e) =>
            onChange({ ...material, grain_scale: Number(e.target.value) })
          }
        />
      </label>
    </section>
  );
}
