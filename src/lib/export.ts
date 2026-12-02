import type { Dimensions, Finish, Sketch, ViewMode } from "../data";
import { hasCompleteDimensions } from "../data";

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

interface SelectionExport {
  projectName: string;
  finish: Finish;
  sketch: Sketch;
  intention: string;
  view: ViewMode;
  validated: boolean;
  dimensions: Dimensions;
}

async function fetchImage(url: string) {
  const response = await fetch(url);
  if (!response.ok)
    throw new Error("Une image de la sélection est indisponible.");
  return new Uint8Array(await response.arrayBuffer());
}

export async function exportSelection(selection: SelectionExport) {
  const { zipSync, strToU8 } = await import("fflate");
  const [sketch, render] = await Promise.all([
    fetchImage(selection.sketch.url),
    fetchImage(selection.finish.image),
  ]);
  const metadata = {
    version: 1,
    projet: selection.projectName,
    intention: selection.intention,
    finition: selection.finish.name,
    rendu_valide: selection.validated,
    origine_rendus:
      "Références de la chaise Atto fournies par Anthony pour le hackathon",
    credits: "Visuels Atto © Anthony",
    dimensions: hasCompleteDimensions(selection.dimensions)
      ? dimensionParameters(selection.dimensions)
      : null,
  };
  const extension = selection.finish.image.split(".").pop();
  const imageExtensions: Record<string, string> = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
  };
  const sketchExtension = selection.sketch.file
    ? imageExtensions[selection.sketch.file.type]
    : "jpg";
  const files: Record<string, Uint8Array> = {
    [`croquis.${sketchExtension}`]: sketch,
    [`reference-${selection.finish.id}.${extension}`]: render,
    "projet.json": strToU8(JSON.stringify(metadata, null, 2)),
  };
  if (selection.view === "lifestyle")
    files["reference-en-situation.jpg"] = await fetchImage(
      "/assets/atto-lifestyle.jpg",
    );
  const archive = zipSync(files, { level: 0 });
  downloadBlob(
    new Blob([new Uint8Array(archive)], { type: "application/zip" }),
    `${projectFilename(selection.projectName)}-selection.zip`,
  );
}
