import type { Dimensions } from "../data";

export async function downloadArchive(url: string, filename: string) {
  const response = await fetch(url);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(
      typeof body?.detail === "string"
        ? body.detail
        : "Le téléchargement a échoué. Rechargez le projet puis réessayez.",
    );
  }
  downloadBlob(await response.blob(), filename);
}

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
