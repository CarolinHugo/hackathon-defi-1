// @vitest-environment jsdom
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import App from "./App";
import sourceFixture from "../backend/tests/fixtures/chair-traces.json";
import fitFixture from "../backend/tests/fixtures/chair-fit.json";
import type { Project, SourceSpec } from "./lib/api";

vi.mock("./components/ModelViewer", () => ({
  default: () => <div>Modèle</div>,
}));
afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
});

test("a save conflict restores the other tab's draft before fitting and adoption", async () => {
  const asset = {
    id: "fixture",
    name: "Dessin",
    url: "/drawing.png",
    width: 512,
    height: 512,
  };
  const initial: Project = {
    id: "chair",
    name: "Chaise",
    revision: 1,
    stage: "renders",
    updated_at: 1,
    settings: { finish: "natural", intention: "", camera: "sketch", scene: "" },
    dimensions: { width: "", height: "", depth: "", thickness: "" },
    original: asset,
    sketch: asset,
    crop: null,
    validated_variant_id: null,
    clean_validation: { asset, job_id: "clean", signature: "clean" },
    geometry: null,
    geometry_draft: sourceFixture as unknown as SourceSpec,
    jobs: [],
    cad: null,
  };
  const remote = {
    ...initial,
    revision: 2,
    geometry_draft: {
      ...initial.geometry_draft!,
      dimensions: { ...sourceFixture.dimensions, width: 600 },
    },
  };
  let fitted: SourceSpec | undefined;
  let adopted: SourceSpec | undefined;
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    if (!init?.method)
      return Response.json(url.endsWith("/projects") ? [initial] : remote);
    const body = JSON.parse(init.body as string);
    if (init.method === "PATCH")
      return Response.json(
        { detail: "Le projet a changé dans un autre onglet." },
        { status: 409 },
      );
    if (url.endsWith("/geometry/fit")) {
      fitted = body.spec;
      expect(body.revision).toBe(2);
      return Response.json({
        ...fitFixture,
        base_revision: 2,
        spec: { ...body.spec, traces: fitFixture.spec.traces },
      });
    }
    adopted = body.spec;
    return Response.json({ ...remote, revision: 3, geometry_draft: body.spec });
  });
  render(<App />);
  await screen.findByRole("spinbutton", { name: /Largeur hors tout/ });
  fireEvent.change(
    screen.getByRole("spinbutton", { name: /Profondeur hors tout/ }),
    { target: { value: "460" } },
  );
  await screen.findByText("Le projet a changé dans un autre onglet.");
  await waitFor(() =>
    expect(
      screen.getByRole("spinbutton", { name: /Largeur hors tout/ }),
    ).toHaveProperty("value", "600"),
  );
  expect(
    screen.getByRole("spinbutton", { name: /Profondeur hors tout/ }),
  ).toHaveProperty("value", "450");
  fireEvent.click(
    screen.getByRole("button", { name: "Proposer un ajustement des appuis" }),
  );
  fireEvent.click(
    await screen.findByRole("button", {
      name: "Utiliser ces appuis et voir le modèle",
    }),
  );
  await waitFor(() => expect(adopted).toBeDefined());
  expect(fitted?.dimensions).toEqual({
    ...sourceFixture.dimensions,
    width: 600,
  });
  expect(adopted?.dimensions).toEqual(fitted?.dimensions);
});
