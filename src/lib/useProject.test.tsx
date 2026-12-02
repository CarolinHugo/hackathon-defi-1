// @vitest-environment jsdom
import { StrictMode } from "react";
import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { useProject } from "./useProject";
import type { Project } from "./api";

const initial: Project = {
  id: "chair",
  name: "Chaise",
  revision: 0,
  stage: "sketch",
  updated_at: 1,
  settings: {
    finish: "blue",
    intention: "Du bois",
    camera: "sketch",
    scene: "Une pièce claire",
  },
  dimensions: { height: "", width: "", depth: "", thickness: "" },
  original: null,
  sketch: null,
  crop: null,
  validated_variant_id: null,
  jobs: [],
  cad: null,
};

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
});

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

test("opening an empty workspace under StrictMode creates one project", async () => {
  let created = 0;
  vi.stubGlobal("fetch", async (_url: string, init?: RequestInit) => {
    if (init?.method === "POST") {
      created++;
      return Response.json(initial);
    }
    return Response.json([]);
  });
  const { result } = renderHook(() => useProject(vi.fn()), {
    wrapper: StrictMode,
  });
  await waitFor(() => expect(result.current.project?.id).toBe("chair"));
  expect(created).toBe(1);
});

test("an edit waits for an in-flight crop and uses its new revision", async () => {
  const crop = deferred<Response>();
  const requests: { method: string; body: Record<string, unknown> }[] = [];
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    if (!init?.method) return Response.json([initial]);
    const body = JSON.parse(init.body as string);
    requests.push({ method: init.method, body });
    if (url.endsWith("/crop")) return crop.promise;
    return Response.json({ ...initial, name: body.name, revision: 2 });
  });
  const { result } = renderHook(() => useProject(vi.fn()));
  await waitFor(() => expect(result.current.project).not.toBeNull());
  let operation!: Promise<Project>;
  act(() => {
    operation = result.current.perform("/crop", {
      x: 0,
      y: 0,
      width: 10,
      height: 10,
    });
  });
  await waitFor(() => expect(requests).toHaveLength(1));
  let edit!: Promise<unknown>;
  act(() => {
    edit = result.current.patch({ name: "Mon cadrage" });
  });
  try {
    expect(requests.filter((r) => r.method === "PATCH")).toHaveLength(0);
  } finally {
    crop.resolve(Response.json({ ...initial, revision: 1 }));
    await act(async () => {
      await Promise.all([operation, edit]);
    });
  }
  expect(requests.find((r) => r.method === "PATCH")?.body.revision).toBe(1);
  expect(result.current.project?.name).toBe("Mon cadrage");
});

test("an edit made while switching projects cannot rename the new project", async () => {
  const other = { ...initial, id: "other", name: "Autre meuble" };
  const switching = deferred<Response>();
  const writes: string[] = [];
  const onError = vi.fn();
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    if (init?.method === "PATCH") {
      writes.push(url);
      return Response.json({ ...other, name: "Ancienne chaise", revision: 1 });
    }
    if (url.endsWith("/other")) return switching.promise;
    return Response.json([initial, other]);
  });
  const { result } = renderHook(() => useProject(onError));
  await waitFor(() => expect(result.current.project?.id).toBe("chair"));
  let selection!: Promise<void>;
  act(() => {
    selection = result.current.select("other");
  });
  let edit!: Promise<unknown>;
  act(() => {
    edit = result.current.patch({ name: "Ancienne chaise" });
  });
  switching.resolve(Response.json(other));
  await act(async () => {
    await Promise.all([selection, edit]);
  });
  expect(result.current.project?.name).toBe("Autre meuble");
  expect(writes).toEqual([]);
  expect(onError).toHaveBeenCalled();
});

test("a revision conflict drops queued snapshots without overwriting another tab", async () => {
  const conflict = deferred<Response>();
  const remote = {
    ...initial,
    revision: 1,
    settings: {
      ...initial.settings,
      finish: "clay" as const,
      intention: "Autre onglet",
    },
  };
  let patches = 0;
  const onError = vi.fn();
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    if (init?.method === "PATCH") {
      patches++;
      if (patches === 1) return conflict.promise;
      const body = JSON.parse(init.body as string);
      return Response.json({ ...remote, settings: body.settings, revision: 2 });
    }
    return Response.json(url.endsWith("/projects") ? [initial] : remote);
  });
  const { result } = renderHook(() => useProject(onError));
  await waitFor(() => expect(result.current.project?.id).toBe("chair"));
  let first!: Promise<unknown>, second!: Promise<unknown>;
  act(() => {
    first = result.current.patch({
      settings: { ...initial.settings, intention: "B" },
    });
  });
  await waitFor(() => expect(patches).toBe(1));
  act(() => {
    second = result.current.patch({
      settings: { ...initial.settings, intention: "BC" },
    });
  });
  conflict.resolve(
    Response.json({ detail: "Le projet a changé" }, { status: 409 }),
  );
  await act(async () => {
    await Promise.all([first, second]);
  });
  expect(result.current.project?.settings.finish).toBe("clay");
  expect(result.current.project?.settings.intention).toBe("Autre onglet");
  expect(patches).toBe(1);
  expect(onError).toHaveBeenCalled();
});

test("a fitting query waits for saved edits and never replaces the project with its result", async () => {
  const saving = deferred<Response>();
  const requests: { url: string; revision: number }[] = [];
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    if (!init?.method) return Response.json([initial]);
    const body = JSON.parse(init.body as string);
    requests.push({ url, revision: body.revision });
    if (init.method === "PATCH") return saving.promise;
    return Response.json({
      ready: true,
      base_revision: 1,
      spec: { source_asset_id: "drawing" },
    });
  });
  const { result } = renderHook(() => useProject(vi.fn()));
  await waitFor(() => expect(result.current.project?.id).toBe("chair"));
  let write!: Promise<unknown>;
  let query!: Promise<unknown>;
  act(() => {
    write = result.current.patch({ name: "Mes dimensions" });
    query = result.current.query("/geometry/fit", {
      spec: { source_asset_id: "drawing" },
    });
  });
  await waitFor(() => expect(requests).toHaveLength(1));
  saving.resolve(
    Response.json({ ...initial, name: "Mes dimensions", revision: 1 }),
  );
  await act(async () => {
    await Promise.all([write, query]);
  });
  expect(requests[1]).toEqual({
    url: "/api/projects/chair/geometry/fit",
    revision: 1,
  });
  expect(result.current.project?.name).toBe("Mes dimensions");
  expect(result.current.project?.id).toBe("chair");
});
