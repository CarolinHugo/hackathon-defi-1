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
export type TraceGroup =
  | "back_quad"
  | "back_outline"
  | "hole_outline"
  | "seat_quad"
  | "seat_outline"
  | "frame_quad"
  | "shell_profile"
  | "frame_path";
export type TraceSet = Record<TraceGroup, [number, number][]>;
export type GeometryDimension =
  | "width"
  | "height"
  | "depth"
  | "seat_height"
  | "shell_thickness"
  | "frame_thickness"
  | "frame_width"
  | "frame_inset";
export interface SourceSpec {
  source_asset_id: string;
  traces: TraceSet;
  dimensions: Record<GeometryDimension, number>;
}
export interface GeometryDraft {
  source_asset_id: string;
  traces: TraceSet;
  dimensions: Record<GeometryDimension, string | number>;
}
export interface GeometryQuality {
  ready: boolean;
  closed_parts: number;
  part_count: number;
  opening_count: number;
  dimensions: {
    key: GeometryDimension;
    requested_mm: number;
    actual_mm: number;
    error_mm: number;
    pass: boolean;
  }[];
  contacts: {
    part: string;
    gap_mm: number | null;
    overlap_mm2: number;
    pass: boolean;
  }[];
}
export interface FitProposal {
  ready: boolean;
  spec: SourceSpec;
  reason: string;
  base_revision: number;
  base_fingerprint: string;
  changes: {
    group: string;
    point: number;
    before: [number, number];
    after: [number, number];
    distance_source: number;
  }[];
  before?: GeometryQuality;
  quality?: GeometryQuality;
}
export interface SourceModel {
  id: string;
  fingerprint: string;
  validated: boolean;
  dirty: boolean;
  source_asset: Asset;
  spec: SourceSpec;
  urls: Record<string, string>;
  bounds_mm: number[][];
  quality?: GeometryQuality;
}
export interface ProductionSettings {
  stock_width?: number | string;
  stock_height?: number | string;
  tool_diameter?: number | string;
  gap?: number | string;
  plies?: number | string;
  bending?: "laminated";
  assembly_notes?: string;
  workshop?: WorkshopPlan;
  corner_plan?: CornerPlan;
}
export const MANUFACTURING_REPORT_VERSION = 3;
export interface WorkshopPlan {
  fasteners?: string;
  fastener_positions?: string;
  drilling?: string;
  mold?: string;
  adhesive?: string;
  clamping?: string;
  cure_hours?: number | string;
  grain?: string;
  example?: boolean;
}
export interface CornerPlan {
  geometry_fingerprint: string;
  cutting_fingerprint: string;
  tool_diameter_mm: number;
  operations: Record<string, { method: "manual_finish"; instructions: string }>;
}
export interface ProductionResult {
  id: string;
  validated: boolean;
  files: string[];
  urls: Record<string, string>;
  geometry_id: string;
  batch_id: string;
  metadata?: { manufacturing?: ManufacturingReport };
}
export interface ManufacturingReport {
  version: number;
  ready: boolean;
  approval_ready: boolean;
  geometry_fingerprint: string;
  cutting_fingerprint: string;
  preparation: {
    status: "documented" | "incomplete";
    missing_workshop_fields: { key: string; label: string }[];
    unresolved_part_ids: string[];
    corner_plan_matches: boolean;
    corner_operations: {
      part_id: string;
      method: "manual_finish";
      instructions: string;
      deviation_mm: number;
    }[];
    workshop: WorkshopPlan;
  };
  parts_count: number;
  tool_diameter_mm: number;
  gap_mm: number;
  parts: {
    part_id: string;
    name: string;
    thickness_mm: number;
    width_mm: number;
    height_mm: number;
    holes: number;
  }[];
  sheets: {
    thickness_mm: number;
    parts_count: number;
    utilization_percent: number;
    min_clearance_mm: number | null;
  }[];
  issues: {
    severity: "blocker" | "warning";
    code: string;
    part_id: string;
    message: string;
    deviation_mm?: number;
  }[];
}
export const isCurrentManufacturingReport = (
  report?: ManufacturingReport,
): report is ManufacturingReport =>
  Boolean(
    report &&
    report.version === MANUFACTURING_REPORT_VERSION &&
    report.cutting_fingerprint,
  );
export interface Project {
  production_settings?: ProductionSettings;
  production?: ProductionResult | null;
  geometry?: SourceModel | null;
  geometry_draft?: GeometryDraft | null;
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
  validated_scene_id?: string | null;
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
  kind: "render" | "analysis" | "scene" | "clean" | "trace" | "views";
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
    description?: string;
    points_a_verifier?: string[];
    cotes_lisibles?: string[];
    supported?: boolean;
    reason?: string;
    warnings?: string[];
    traces?: TraceSet;
    visible_dimensions?: {
      field: string;
      value: number;
      unit: string;
      source_text: string;
      confidence: number;
    }[];
  } | null;
  parent_id: string | null;
  geometry?: SourceModel | null;
  views?: { key: string; name: string; asset: Asset }[];
  model_url?: string;
  variants?: { asset: Asset; name: string; seed: number }[];
  drawing_intention?: string;
}
export type ProjectChanges = Partial<
  Pick<
    Project,
    | "name"
    | "settings"
    | "dimensions"
    | "stage"
    | "drawing_intention"
    | "geometry_draft"
    | "production_settings"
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
