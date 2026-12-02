// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { RenderWorkspace } from "./RenderWorkspace";
import { FabricationWorkspace } from "./FabricationWorkspace";
import type { Job, Project } from "../lib/api";

const asset = {
  id: "sketch",
  name: "Dessin",
  url: "/sketch.png",
  width: 100,
  height: 100,
};
const project: Project = {
  id: "chair",
  name: "Chaise",
  revision: 1,
  stage: "renders",
  updated_at: 1,
  settings: {
    finish: "clay",
    intention: "Du bois",
    camera: "sketch",
    scene: "Une pièce claire",
  },
  dimensions: {
    height: "800",
    width: "500",
    depth: "450",
    thickness: "18",
    seatHeight: "450",
    railWidth: "70",
    toolDiameter: "6",
    stockWidth: "1220",
    stockHeight: "2440",
    assembly: "manual",
  },
  original: asset,
  sketch: asset,
  crop: null,
  validated_variant_id: "render-b",
  jobs: [],
  cad: null,
};
function job(
  id: string,
  kind: Job["kind"],
  parent_id: string | null = null,
): Job {
  return {
    id,
    kind,
    parent_id,
    project_id: "chair",
    status: "succeeded",
    phase: "Terminé",
    error: null,
    settings: project.settings,
    sketch: asset,
    output: { ...asset, id, url: `/${id}.png` },
    seed: 1,
    created_at: 1,
    started_at: 1,
    finished_at: 2,
    result: null,
  };
}
afterEach(cleanup);

test("lifestyle gallery only presents scenes from the currently validated furniture", () => {
  const { container } = render(
    <RenderWorkspace
      project={{
        ...project,
        jobs: [
          job("scene-a", "scene", "render-a"),
          job("render-b", "render"),
          job("render-a", "render"),
        ],
      }}
      busy={false}
      selectedId={null}
      onSelect={vi.fn()}
      onSettings={vi.fn()}
      onGenerate={vi.fn()}
      onValidate={vi.fn()}
      onContinue={vi.fn()}
      onShowSketch={vi.fn()}
    />,
  );
  fireEvent.click(
    screen.getByRole("button", { name: "En situation" }),
  );
  expect(container.querySelector('img[src="/scene-a.png"]')).toBeNull();
  expect(container.querySelector('img[src="/render-b.png"]')).not.toBeNull();
});

test("a manually assembled model can be built without screw measurements", () => {
  render(
    <FabricationWorkspace
      project={project}
      busy={false}
      onDimensionsChange={vi.fn()}
      onGenerate={vi.fn()}
      onValidate={vi.fn()}
    />,
  );
  fireEvent.change(
    screen.getByRole("combobox", { name: "Gabarit de construction" }),
    { target: { value: "panel-chair-v1" } },
  );
  expect(
    (
      screen.getByRole("button", {
        name: "Construire le modèle 3D",
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(false);
});
