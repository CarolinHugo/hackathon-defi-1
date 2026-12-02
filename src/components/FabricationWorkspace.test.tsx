// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { FabricationWorkspace } from "./FabricationWorkspace";
import { SummaryWorkspace } from "./SummaryWorkspace";
import type { Project } from "../lib/api";

vi.mock("./ModelViewer", () => ({ default: () => <div>Modèle</div> }));
afterEach(cleanup);

function project(): Project {
  const files = [
    "cutting-3mm.svg",
    "cutting-3mm.dxf",
    "technical-plan.svg",
    "technical-plan.pdf",
    "cut-list.csv",
    "manufacturing-report.json",
    "assembly-guide.html",
  ];
  return {
    id: "chair",
    jobs: [
      { id: "views", kind: "views" },
      { id: "scene", kind: "scene", status: "succeeded", parent_id: "views" },
    ],
    validated_variant_id: "views",
    validated_scene_id: "scene",
    geometry: {
      id: "geometry",
      validated: true,
      spec: { dimensions: { shell_thickness: 9 } },
      urls: { "model.glb": "/model.glb" },
    },
    production_settings: {
      stock_width: 1220,
      stock_height: 2440,
      tool_diameter: 6,
      gap: 15,
      plies: 3,
      bending: "laminated",
      assembly_notes: "Fixations sur gabarit à contrôler avec l’atelier.",
    },
    production: {
      id: "p1",
      validated: false,
      geometry_id: "geometry",
      batch_id: "views",
      files,
      urls: Object.fromEntries(files.map((f) => [f, "/files/" + f])),
      metadata: {
        manufacturing: {
          version: 2,
          ready: true,
          parts_count: 1,
          tool_diameter_mm: 6,
          gap_mm: 15,
          issues: [],
          sheets: [
            {
              thickness_mm: 3,
              parts_count: 1,
              utilization_percent: 30,
              min_clearance_mm: null,
            },
          ],
          parts: [
            {
              part_id: "P01",
              name: "shell-ply-1",
              thickness_mm: 3,
              width_mm: 600,
              height_mm: 732.4,
              holes: 1,
            },
          ],
        },
      },
    },
  } as unknown as Project;
}
function callbacks() {
  return {
    busy: false,
    onSettings: vi.fn(),
    onGenerate: vi.fn(),
    onValidate: vi.fn(),
    onSummary: vi.fn(),
    onRenders: vi.fn(),
  };
}

test("fabrication exposes the inventory and the PDF, SVG and DXF downloads", () => {
  render(<FabricationWorkspace project={project()} {...callbacks()} />);
  expect(
    screen.getByRole("table", { name: "Nomenclature des pièces" }),
  ).toBeTruthy();
  expect(screen.getByText("P01")).toBeTruthy();
  expect(
    screen
      .getByRole("link", { name: "Télécharger le plan PDF" })
      .getAttribute("href"),
  ).toBe("/files/technical-plan.pdf");
  expect(
    screen.getByRole("link", { name: /DXF.*3 mm/ }).getAttribute("href"),
  ).toBe("/files/cutting-3mm.dxf");
  expect(
    screen.getByRole("link", { name: /SVG.*3 mm/ }).getAttribute("href"),
  ).toBe("/files/cutting-3mm.svg");
});

test("human approval cannot bypass a blocked cutter access report", () => {
  const p = project();
  p.production!.metadata!.manufacturing!.ready = false;
  p.production!.metadata!.manufacturing!.issues = [
    {
      severity: "blocker",
      code: "inaccessible_hole",
      part_id: "P01",
      message: "P01 : ouverture trop petite pour la fraise.",
    },
  ];
  render(<FabricationWorkspace project={p} {...callbacks()} />);
  expect(
    screen.getByText(/P01 : ouverture trop petite pour la fraise/),
  ).toBeTruthy();
  fireEvent.click(screen.getByRole("checkbox"));
  expect(
    screen.getByRole("button", { name: "Valider le dossier" }),
  ).toHaveProperty("disabled", true);
});

test("an older dossier must be regenerated to obtain the manufacturing report", () => {
  const p = project();
  delete p.production!.metadata;
  render(<FabricationWorkspace project={p} {...callbacks()} />);
  expect(
    screen.getByText(
      /Régénérez le dossier pour obtenir les contrôles de découpe/,
    ),
  ).toBeTruthy();
  fireEvent.click(screen.getByRole("checkbox"));
  expect(
    screen.getByRole("button", { name: "Valider le dossier" }),
  ).toHaveProperty("disabled", true);
});

test("an obsolete report cannot authorize the dossier with current checks", () => {
  const p = project();
  p.production!.metadata!.manufacturing!.version = 1;
  render(<FabricationWorkspace project={p} {...callbacks()} />);
  expect(
    screen.getByText(
      /Régénérez le dossier pour obtenir les contrôles de découpe/,
    ),
  ).toBeTruthy();
  fireEvent.click(screen.getByRole("checkbox"));
  expect(
    screen.getByRole("button", { name: "Valider le dossier" }),
  ).toHaveProperty("disabled", true);
});

test("the summary sends an approved obsolete report back to fabrication", () => {
  const p = project();
  p.settings = {
    finish: "natural",
    camera: "sketch",
    intention: "",
    scene: "Pièce claire",
  };
  p.jobs[1].settings = p.settings;
  p.jobs[1].output = {
    id: "scene",
    url: "/scene.png",
    name: "Situation",
    width: 10,
    height: 10,
  };
  p.clean_validation = {
    asset: p.jobs[1].output,
    job_id: "clean",
    signature: "clean",
  };
  p.production!.validated = true;
  p.production!.metadata!.manufacturing!.version = 1;
  const onStage = vi.fn();
  render(
    <SummaryWorkspace
      project={p}
      busy={false}
      onStage={onStage}
      onPackage={vi.fn()}
    />,
  );
  expect(
    screen.getByRole("button", {
      name: "Télécharger le package de production",
    }),
  ).toHaveProperty("disabled", true);
  fireEvent.click(
    screen.getByRole("button", { name: "Mettre à jour le dossier CNC" }),
  );
  expect(onStage).toHaveBeenCalledWith("fabrication");
});

test("a regenerated dossier cannot inherit the prior review checkbox", () => {
  const p = project(),
    actions = callbacks();
  const { rerender } = render(
    <FabricationWorkspace project={p} {...actions} />,
  );
  fireEvent.click(screen.getByRole("checkbox"));
  expect(
    screen.getByRole("button", { name: "Valider le dossier" }),
  ).toHaveProperty("disabled", false);
  rerender(
    <FabricationWorkspace
      project={{ ...p, production: { ...p.production!, id: "p2" } }}
      {...actions}
    />,
  );
  expect(screen.getByRole("checkbox")).toHaveProperty("checked", false);
  expect(
    screen.getByRole("button", { name: "Valider le dossier" }),
  ).toHaveProperty("disabled", true);
});

test("the chosen gap is shown unchanged and cannot be smaller than the cutter", () => {
  const p = project();
  p.production_settings!.gap = 3;
  render(<FabricationWorkspace project={p} {...callbacks()} />);
  expect(
    screen.getByRole("spinbutton", { name: /Espace entre pièces/ }),
  ).toHaveProperty("value", "3");
  expect(
    screen.getByText(
      /L’espace doit être au moins égal au diamètre de la fraise/,
    ),
  ).toBeTruthy();
  expect(
    screen.getByRole("button", { name: "Générer le dossier du même meuble" }),
  ).toHaveProperty("disabled", true);
});
