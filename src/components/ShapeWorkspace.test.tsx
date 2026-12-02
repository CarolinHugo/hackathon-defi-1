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

// The fitting RPC is replaced at the component boundary; geometry is exercised
// against these real source/fit fixtures by the API tests.
import sourceFixture from "../../backend/tests/fixtures/chair-traces.json";
import fitFixture from "../../backend/tests/fixtures/chair-fit.json";
import { act } from "@testing-library/react";
import type { SourceSpec, FitProposal } from "../lib/api";
const sourceSpec = sourceFixture as unknown as SourceSpec;
const fitResponse = fitFixture as unknown as FitProposal;
function fittingProject(): Project {
  const asset = {
    id: sourceSpec.source_asset_id,
    name: "Dessin",
    url: "/fixture.png",
    width: 512,
    height: 512,
  };
  return {
    id: "chair",
    name: "Chaise",
    revision: 1,
    stage: "renders",
    updated_at: 1,
    settings: { finish: "natural", intention: "", camera: "sketch", scene: "" },
    dimensions: { height: "", width: "", depth: "", thickness: "" },
    original: asset,
    sketch: asset,
    crop: null,
    clean_validation: { asset, job_id: "clean", signature: "source" },
    validated_variant_id: null,
    geometry: null,
    geometry_draft: sourceSpec,
    jobs: [],
    cad: null,
  };
}
function fittingCallbacks() {
  return {
    onSaveDraft: vi.fn(),
    onPropose: vi.fn(),
    onBuild: vi.fn(),
    onValidate: vi.fn(),
    onContinue: vi.fn(),
    onSketch: vi.fn(),
  };
}

test.each([false, true])(
  "zero-change fit feedback follows readiness (%s)",
  async (ready) => {
    render(
      <ShapeWorkspace
        project={fittingProject()}
        busy={false}
        saving={false}
        onFit={vi
          .fn()
          .mockResolvedValue({
            ...fitResponse,
            ready,
            changes: [],
            reason: ready
              ? "Appuis conformes."
              : "Corrigez les tracés manuellement.",
          })}
        {...fittingCallbacks()}
      />,
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Proposer un ajustement des appuis" }),
    );
    await screen.findByText(
      ready ? "Appuis conformes." : "Corrigez les tracés manuellement.",
    );
    expect(screen.queryByText("Aucun ajustement nécessaire.") !== null).toBe(
      ready,
    );
    if (!ready) {
      expect(
        screen.getByText(
          "Aucun ajustement automatique proposé. Corrigez les tracés manuellement.",
        ),
      ).toBeTruthy();
      expect(
        screen.queryByRole("button", {
          name: "Utiliser ces appuis et voir le modèle",
        }),
      ).toBeNull();
    }
  },
);

test("a fitting proposal preserves the draft until the designer explicitly adopts it", async () => {
  const callbacks = fittingCallbacks();
  const onFit = vi.fn().mockResolvedValue(fitResponse);
  render(
    <ShapeWorkspace
      project={fittingProject()}
      busy={false}
      saving={false}
      onFit={onFit}
      {...callbacks}
    />,
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Proposer un ajustement des appuis" }),
  );
  const adopt = await screen.findByRole("button", {
    name: "Utiliser ces appuis et voir le modèle",
  });
  expect(callbacks.onBuild).not.toHaveBeenCalled();
  expect(callbacks.onSaveDraft).not.toHaveBeenCalled();
  fireEvent.click(adopt);
  expect(callbacks.onBuild).toHaveBeenCalledWith(fitResponse.spec);
  expect(callbacks.onValidate).not.toHaveBeenCalled();
});

test("changing a dimension while fitting discards the old proposal", async () => {
  let resolve!: (r: FitProposal) => void;
  const pending = new Promise<FitProposal>((done) => (resolve = done));
  const callbacks = fittingCallbacks();
  render(
    <ShapeWorkspace
      project={fittingProject()}
      busy={false}
      saving={false}
      onFit={() => pending}
      {...callbacks}
    />,
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Proposer un ajustement des appuis" }),
  );
  fireEvent.change(
    screen.getByRole("spinbutton", { name: /Largeur hors tout/ }),
    { target: { value: "600" } },
  );
  await act(async () => resolve(fitResponse));
  expect(
    screen.queryByRole("button", {
      name: "Utiliser ces appuis et voir le modèle",
    }),
  ).toBeNull();
  expect(
    (
      screen.getByRole("spinbutton", {
        name: /Largeur hors tout/,
      }) as HTMLInputElement
    ).value,
  ).toBe("600");
  expect(callbacks.onBuild).not.toHaveBeenCalled();
});

test("a proposal cannot silently replace the chosen dimensions", async () => {
  const altered = {
    ...fitResponse,
    spec: {
      ...fitResponse.spec,
      dimensions: { ...fitResponse.spec.dimensions, width: 999 },
    },
  };
  render(
    <ShapeWorkspace
      project={fittingProject()}
      busy={false}
      saving={false}
      onFit={async () => altered}
      {...fittingCallbacks()}
    />,
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Proposer un ajustement des appuis" }),
  );
  await screen.findByRole("alert");
  expect(
    screen.queryByRole("button", {
      name: "Utiliser ces appuis et voir le modèle",
    }),
  ).toBeNull();
  expect(
    (
      screen.getByRole("spinbutton", {
        name: /Largeur hors tout/,
      }) as HTMLInputElement
    ).value,
  ).toBe("500");
});

test("geometric conflicts stay visible and cannot be approved by checking the comparison box", () => {
  const project = fittingProject();
  project.geometry = {
    id: "g",
    fingerprint: "input",
    validated: false,
    dirty: false,
    source_asset: project.clean_validation!.asset,
    spec: sourceSpec,
    urls: { "model.glb": "/model.glb", "quality.json": "/quality.json" },
    bounds_mm: [
      [0, 0, 0],
      [500, 450, 800],
    ],
    quality: fitResponse.before,
  };
  render(
    <ShapeWorkspace
      project={project}
      busy={false}
      saving={false}
      {...fittingCallbacks()}
    />,
  );
  expect(screen.getByText("Points à corriger avant validation")).toBeTruthy();
  fireEvent.click(
    screen.getByRole("checkbox", {
      name: "J’ai comparé le croquis, les contours, les ouvertures et les proportions de l’aperçu.",
    }),
  );
  expect(
    (
      screen.getByRole("button", {
        name: "Valider cette forme",
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(true);
  expect(
    screen
      .getByRole("link", { name: "Télécharger les contrôles en JSON" })
      .getAttribute("href"),
  ).toBe("/quality.json");
});
