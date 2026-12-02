import type { Dimensions } from "../data";

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function projectFilename(name: string) {
  return (
    name
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "") || "projet"
  );
}

export function dimensionParameters(dimensions: Dimensions) {
  return {
    hauteur_totale_mm: Number(dimensions.height),
    largeur_mm: Number(dimensions.width),
    profondeur_mm: Number(dimensions.depth),
    epaisseur_panneau_mm: Number(dimensions.thickness),
  };
}
