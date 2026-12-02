// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ShapeWorkspace } from "./ShapeWorkspace";
import { emptyTraces } from "./TraceEditor";
import type { Project } from "../lib/api";
vi.mock("./ModelViewer", () => ({ default: () => <div>Modèle</div> }));
afterEach(cleanup);
test("measurement edits are saved before navigation and immediately prevent accepting the previous geometry", () => {
  const traces = emptyTraces();
  const dimensions = {
    width: 500,
    height: 800,
    depth: 450,
    seat_height: 450,
    shell_thickness: 9,
    frame_thickness: 18,
    frame_width: 32,
    frame_inset: 12,
  };
  const source = {
    id: "drawing",
    url: "/drawing.png",
    width: 512,
    height: 512,
    name: "Dessin",
  };
  const project = {
    id: "p",
    clean_validation: { asset: source },
    geometry: {
      id: "g",
      validated: true,
      dirty: false,
      spec: { source_asset_id: source.id, traces, dimensions },
      urls: { "model.glb": "/model.glb" },
    },
    jobs: [],
  } as unknown as Project;
  const onSaveDraft = vi.fn();
  render(
    <ShapeWorkspace
      project={project}
      busy={false}
      saving={false}
      onSaveDraft={onSaveDraft}
      onPropose={vi.fn()}
      onBuild={vi.fn()}
      onValidate={vi.fn()}
      onContinue={vi.fn()}
      onSketch={vi.fn()}
    />,
  );
  fireEvent.change(
    screen.getByRole("spinbutton", { name: /Largeur hors tout/ }),
    { target: { value: "600" } },
  );
  expect(onSaveDraft).toHaveBeenCalledWith(
    expect.objectContaining({
      dimensions: expect.objectContaining({ width: "600" }),
    }),
  );
  expect(
    screen.queryByRole("button", { name: "Passer aux quatre vues" }),
  ).toBeNull();
});
