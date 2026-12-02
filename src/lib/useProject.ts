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
  const committed = useRef<Project | null>(null);
  const pending = useRef<
    { key: number; projectId: string; changes: ProjectChanges }[]
  >([]);
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const sequence = useRef(0);
  const initialized = useRef(false);
  const errorHandler = useRef(onError);
  errorHandler.current = onError;

  function publish() {
    if (!committed.current) return;
    setProject(
      pending.current
        .filter((item) => item.projectId === committed.current!.id)
        .reduce((p, item) => ({ ...p, ...item.changes }), committed.current),
    );
    setSaving(pending.current.length > 0);
  }
  function accept(p: Project) {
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
    pending.current.push({ key, projectId, changes });
    publish();
    const task = enqueue(async () => {
      const current = committed.current!;
      try {
        requireProject(projectId);
        const next = await api<Project>(projectPath(current.id), {
          method: "PATCH",
          body: JSON.stringify({ revision: current.revision, ...changes }),
        });
        committed.current = next;
        setProjects((items) => items.map((p) => (p.id === next.id ? next : p)));
      } catch (error) {
        errorHandler.current(
          error instanceof Error ? error.message : "Sauvegarde impossible.",
        );
        committed.current = await api<Project>(projectPath(current.id)).catch(
          () => current,
        );
      } finally {
        pending.current = pending.current.filter((item) => item.key !== key);
        publish();
      }
    });
    return task;
  }

  function requireProject(id: string) {
    if (committed.current?.id !== id)
      throw new Error(
        "Le projet actif a changé. Reprenez la modification dans le projet concerné.",
      );
    return committed.current;
  }

  function perform(suffix: string, body: unknown) {
    const id = committed.current!.id;
    return enqueue(async () => {
      const current = requireProject(id);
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

  function upload(file: File) {
    const id = committed.current!.id;
    return enqueue(async () => {
      const current = requireProject(id);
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
    return enqueue(async () => {
      const current = requireProject(id);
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
    patch,
    perform,
    upload,
    select,
    create,
    refresh,
    generate,
    retry: load,
  };
}
