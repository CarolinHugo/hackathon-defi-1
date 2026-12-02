import type { Dimensions, FinishId, Stage } from "../data";

export interface Asset {
  id: string;
  url: string;
  name: string;
  width: number;
  height: number;
}
export interface Material {
  wood: string;
  finish: "natural" | "oiled" | "painted";
  color: string;
  roughness: number;
  grain_scale: number;
}
export interface Settings {
  material?: Material;
  finish: FinishId;
  intention: string;
  camera: "sketch" | "front" | "side" | "top" | "perspective";
  scene: string;
}
export interface Project {
  id: string;
  name: string;
  revision: number;
  settings: Settings;
  dimensions: Dimensions;
  stage: Stage;
  original: Asset | null;
  sketch: Asset | null;
  crop: { x: number; y: number; width: number; height: number } | null;
  validated_variant_id: string | null;
  updated_at: number;
  corrected?: Asset | null;
  correction?: { corners: [number, number][] } | null;
  drawing_intention?: string;
  clean_validation?: { asset: Asset; job_id: string; signature: string } | null;
  jobs: Job[];
  cad: {
    id: string;
    validated: boolean;
    files: string[];
    urls: Record<string, string>;
  } | null;
}
export interface Job {
  id: string;
  project_id: string;
  kind: "render" | "analysis" | "scene" | "clean";
  status: "queued" | "running" | "succeeded" | "failed";
  phase: string;
  error: string | null;
  settings: Settings;
  sketch: Asset;
  output: Asset | null;
  seed: number;
  created_at: number;
  started_at: number | null;
  finished_at: number | null;
  result: {
    description: string;
    points_a_verifier: string[];
    cotes_lisibles: string[];
  } | null;
  parent_id: string | null;
  variants?: { asset: Asset; name: string; seed: number }[];
  drawing_intention?: string;
}
export type ProjectChanges = Partial<
  Pick<
    Project,
    "name" | "settings" | "dimensions" | "stage" | "drawing_intention"
  >
>;

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    headers:
      init?.body instanceof FormData
        ? init.headers
        : { "Content-Type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(
      typeof body?.detail === "string"
        ? body.detail
        : "La demande a échoué. Vérifiez vos données et le serveur local.",
    );
  }
  return response.json();
}

export const projectPath = (id: string) => `/projects/${id}`;
