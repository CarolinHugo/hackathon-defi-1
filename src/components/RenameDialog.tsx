import { useEffect, useRef } from "react";
import { X } from "lucide-react";

interface RenameDialogProps {
  name: string;
  onClose: () => void;
  onSave: (name: string) => void;
}

export function RenameDialog({ name, onClose, onSave }: RenameDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    const input = dialog?.querySelector("input");
    input?.focus();
    input?.select();
    return () => dialog?.close();
  }, []);

  return (
    <dialog
      ref={ref}
      className="project-dialog"
      onCancel={onClose}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <button
        className="icon-button dialog-close"
        aria-label="Fermer"
        onClick={onClose}
      >
        <X size={20} />
      </button>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const data = new FormData(event.currentTarget);
          const nextName = String(data.get("projectName") ?? "").trim();
          if (nextName) onSave(nextName);
        }}
      >
        <h2>Nom du projet</h2>
        <label htmlFor="project-name">Comment s’appelle votre création ?</label>
        <input
          id="project-name"
          name="projectName"
          defaultValue={name}
          maxLength={60}
          pattern={".*\\S.*"}
          required
          autoFocus
        />
        <div className="dialog-actions">
          <button
            className="button button-outline"
            type="button"
            onClick={onClose}
          >
            Annuler
          </button>
          <button className="button button-primary" type="submit">
            Enregistrer
          </button>
        </div>
      </form>
    </dialog>
  );
}
