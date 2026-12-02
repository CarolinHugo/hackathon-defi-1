import type { Dimensions, FinishId, Stage } from "../data";

export interface Asset {
  id: string;
  url: string;
  name: string;
  width: number;
  height: number;
}
export interface Settings {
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
}
export type ProjectChanges = Partial<Pick<Project, "name" | "settings" | "dimensions" | "stage">>;

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    headers: init?.body instanceof FormData ? init.headers : { "Content-Type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "La demande a échoué. Vérifiez vos données et le serveur local.");
  }
  return response.json();
}

export const projectPath = (id: string) => `/projects/${id}`;
