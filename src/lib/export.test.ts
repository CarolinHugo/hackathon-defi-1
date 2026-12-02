import { afterEach, expect, test, vi } from "vitest";
import { downloadArchive } from "./export";

afterEach(() => vi.unstubAllGlobals());

test("a stale archive selection is reported instead of downloading an error page", async () => {
  vi.stubGlobal("fetch", async () =>
    Response.json(
      { detail: "Le rendu retenu a changé. Rechargez le projet." },
      { status: 409 },
    ),
  );
  await expect(
    downloadArchive(
      "/api/projects/chair/export?expected_job_id=old",
      "chair.zip",
    ),
  ).rejects.toThrow("Le rendu retenu a changé");
});
