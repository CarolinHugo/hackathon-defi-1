import { useEffect, useRef, useState } from "react";
import { api, projectPath } from "./api";
import type { Job, Project, ProjectChanges } from "./api";

// Serialize writes so fast edits always use the latest database revision.
export function useProject(onError: (message: string) => void) {
  const [project, setProject] = useState<Project | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [failure, setFailure] = useState("");
  const [draftVersion, setDraftVersion] = useState(0);
  const committed = useRef<Project | null>(null);
  const pending = useRef<
    { key: number; projectId: string; epoch: number; changes: ProjectChanges }[]
  >([]);
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const sequence = useRef(0);
  const initialized = useRef(false);
  const epoch = useRef(0);
  const errorHandler = useRef(onError);
  errorHandler.current = onError;

  function publish() {
    if (!committed.current) return;
    setProject(
      pending.current
        .filter(
          (item) =>
            item.projectId === committed.current!.id &&
            item.epoch === epoch.current,
        )
        .reduce((p, item) => ({ ...p, ...item.changes }), committed.current),
    );
    setSaving(pending.current.some((item) => item.epoch === epoch.current));
  }
  function accept(p: Project) {
    const previous = committed.current;
    if (
      previous?.id === p.id &&
      JSON.stringify(previous.geometry_draft ?? previous.geometry?.spec) !==
        JSON.stringify(p.geometry_draft ?? p.geometry?.spec)
    )
      setDraftVersion((version) => version + 1);
    committed.current = p;
    localStorage.setItem("sketch2cnc-project", p.id);
    setProjects((items) => [p, ...items.filter((item) => item.id !== p.id)]);
    publish();
  }

  async function load() {
    setLoading(true);
    setFailure("");
    try {
      let items = await api<Project[]>("/projects");
      if (!items.length)
        items = [
          await api<Project>("/projects", {
            method: "POST",
            body: JSON.stringify({ name: "Chaise Atto", template: "atto" }),
          }),
        ];
      setProjects(items);
      accept(
        items.find(
          (p) => p.id === localStorage.getItem("sketch2cnc-project"),
        ) ?? items[0],
      );
    } catch (error) {
      setFailure(
        error instanceof Error
          ? error.message
          : "Le serveur local est indisponible.",
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (initialized.current) return;
    initialized.current = true;
    void load();
  }, []);

  function enqueue<T>(run: () => Promise<T>): Promise<T> {
    const task = queue.current.then(run);
    queue.current = task.catch(() => {});
    return task;
  }

  function patch(changes: ProjectChanges) {
    const key = ++sequence.current;
    const projectId = committed.current!.id;
    const version = epoch.current;
    pending.current.push({ key, projectId, epoch: version, changes });
    publish();
    const task = enqueue(async () => {
      const current = committed.current!;
      try {
        if (version !== epoch.current) return;
        requireProject(projectId);
        const next = await api<Project>(projectPath(current.id), {
          method: "PATCH",
          body: JSON.stringify({ revision: current.revision, ...changes }),
        });
        committed.current = next;
        setProjects((items) => items.map((p) => (p.id === next.id ? next : p)));
      } catch (error) {
        epoch.current++;
        errorHandler.current(
          error instanceof Error ? error.message : "Sauvegarde impossible.",
        );
        committed.current = await api<Project>(projectPath(current.id)).catch(
          () => current,
        );
        // Discard the failed form snapshot, including edits made while saving.
        // Its next mount must use the authoritative draft, not the new revision
        // paired with stale values from before a conflict.
        setDraftVersion((version) => version + 1);
      } finally {
        pending.current = pending.current.filter((item) => item.key !== key);
        publish();
      }
    });
    return task;
  }

  function requireProject(id: string, version = epoch.current) {
    if (version !== epoch.current)
      throw new Error(
        "Une sauvegarde a échoué. Vérifiez le projet avant de relancer cette opération.",
      );
    if (committed.current?.id !== id)
      throw new Error(
        "Le projet actif a changé. Reprenez la modification dans le projet concerné.",
      );
    return committed.current;
  }

  function perform(suffix: string, body: unknown) {
    const id = committed.current!.id;
    const version = epoch.current;
    return enqueue(async () => {
      const current = requireProject(id, version);
      const next = await api<Project>(projectPath(current.id) + suffix, {
        method: "POST",
        body: JSON.stringify({
          revision: current.revision,
          ...(body as object),
        }),
      });
      accept(next);
      return next;
    });
  }

  function query<T>(suffix: string, body: unknown): Promise<T> {
    const id = committed.current!.id;
    const version = epoch.current;
    return enqueue(async () => {
      const current = requireProject(id, version);
      return api<T>(projectPath(current.id) + suffix, {
        method: "POST",
        body: JSON.stringify({
          revision: current.revision,
          ...(body as object),
        }),
      });
    });
  }

  function upload(file: File) {
    const id = committed.current!.id;
    const version = epoch.current;
    return enqueue(async () => {
      const current = requireProject(id, version);
      const form = new FormData();
      form.append("file", file);
      accept(
        await api<Project>(
          `${projectPath(current.id)}/sketch?revision=${current.revision}`,
          { method: "POST", body: form },
        ),
      );
    });
  }

  function select(id: string) {
    return enqueue(async () => {
      accept(await api<Project>(projectPath(id)));
    });
  }
  function create() {
    return enqueue(async () => {
      accept(
        await api<Project>("/projects", {
          method: "POST",
          body: JSON.stringify({ name: "Nouveau meuble" }),
        }),
      );
    });
  }
  function refresh() {
    return enqueue(async () => {
      const current = committed.current;
      if (!current) return;
      accept(await api<Project>(projectPath(current.id)));
    });
  }
  function generate(kind: Job["kind"]) {
    const id = committed.current!.id;
    const version = epoch.current;
    return enqueue(async () => {
      const current = requireProject(id, version);
      const job = await api<Job>(projectPath(current.id) + "/jobs", {
        method: "POST",
        body: JSON.stringify({ revision: current.revision, kind }),
      });
      accept(await api<Project>(projectPath(current.id)));
      return job;
    });
  }
  return {
    project,
    projects,
    loading,
    saving,
    failure,
    draftVersion,
    patch,
    perform,
    query,
    upload,
    select,
    create,
    refresh,
    generate,
    retry: load,
  };
}
