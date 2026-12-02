import { useState } from "react";
import { ArrowRight, Check, LoaderCircle, Sparkles, ZoomIn, ZoomOut } from "lucide-react";
import { finishes } from "../data";
import type { Project, Job, Settings } from "../lib/api";

interface Props {
  project: Project;
  busy: boolean;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onSettings: (settings: Settings) => void;
  onGenerate: (kind: Job["kind"]) => void;
  onValidate: (id: string) => void;
  onContinue: () => void;
  onShowSketch: () => void;
}

export function RenderWorkspace({ project, busy, selectedId, onSelect, onSettings, onGenerate, onValidate, onContinue, onShowSketch }: Props) {
  const [zoom, setZoom] = useState(1);
  const jobs = project.jobs ?? [];
  const renders = jobs.filter((job) => job.kind === "render" && job.output);
  const selected = renders.find((job) => job.id === selectedId) ?? renders.find((job) => job.id === project.validated_variant_id) ?? renders[0];
  const active = jobs.find((job) => job.status === "queued" || job.status === "running");
  const error = jobs.find((job) => job.status === "failed");
  const analysis = jobs.find((job) => job.kind === "analysis" && job.result && job.sketch.id === project.sketch?.id);
  const finish = finishes.find((f) => f.id === project.settings.finish)!;
  const validated = Boolean(selected && project.validated_variant_id === selected.id);
  const matching = selected && selected.sketch.id === project.sketch?.id && ["finish", "intention", "camera"].every((key) => selected.settings[key as keyof Settings] === project.settings[key as keyof Settings]);

  return <div className="workbench">
    <div className="preview-column">
      <section className="canvas-panel" aria-label="Aperçu du rendu">
        <div className="canvas-toolbar"><div className="view-switch"><button aria-pressed="true">Studio</button></div>
          <div className="zoom-controls"><button className="icon-button" aria-label="Réduire le rendu" disabled={zoom <= .8} onClick={() => setZoom(Math.max(.8, zoom - .1))}><ZoomOut size={18} /></button>
            <button className="icon-button" aria-label="Agrandir le rendu" disabled={zoom >= 1.4} onClick={() => setZoom(Math.min(1.4, zoom + .1))}><ZoomIn size={18} /></button></div>
        </div>
        <figure className="render-canvas"><div className="image-stage">
          {selected?.output || project.sketch ? <img className="generated-photo" src={selected?.output?.url ?? project.sketch!.url} alt={selected ? "Rendu généré localement à partir du croquis" : "Croquis utilisé pour le prochain rendu"} style={{ transform: `scale(${zoom})` }} /> : <div className="empty-canvas"><Sparkles size={36} /><p>Importez un croquis pour lancer le premier rendu.</p></div>}
        </div><figcaption className="canvas-caption"><span>{selected ? finishes.find((f) => f.id === selected.settings.finish)?.name : "Votre croquis"}</span><span className="reference-credit">{selected ? "Généré en local · à vérifier" : "Vue de départ"}</span></figcaption></figure>
      </section>
      {active && <div className="job-status" role="status"><LoaderCircle className="spin" size={18} /><div><strong>{active.phase}</strong><small>Vous pouvez quitter cet écran. Le résultat sera conservé.</small></div></div>}
      {error && !active && <div className="job-error" role="alert"><strong>La dernière opération a échoué</strong><p>{error.error}</p></div>}
      <section className="variants generated-variants" aria-label="Rendus du projet"><h2>Vos rendus <small>{renders.length}</small></h2><div className="variant-list">
        {renders.length ? renders.map((job, i) => <button key={job.id} className="variant-button" aria-pressed={selected?.id === job.id} onClick={() => { onSelect(job.id); setZoom(1); }}>
          <span className="variant-image"><img src={job.output!.url} alt="" />{project.validated_variant_id === job.id && <span className="variant-check"><Check size={12} /></span>}</span><span>{finishes.find((f) => f.id === job.settings.finish)?.name} · {renders.length - i}</span>
        </button>) : <p className="body-note">Le premier rendu apparaîtra ici après génération.</p>}
      </div></section>
    </div>
    <aside className="inspector" aria-label="Personnalisation du rendu">
      <section><h2>Matière & finition</h2><fieldset className="finish-options"><legend className="sr-only">Choisir une finition</legend>
        {finishes.map((variant) => <label className={`finish-option ${finish.id === variant.id ? "is-selected" : ""}`} key={variant.id} title={variant.name}>
          <input type="radio" name="finish" checked={finish.id === variant.id} onChange={() => onSettings({ ...project.settings, finish: variant.id })} /><span className={`finish-swatch finish-${variant.id}`} style={{ backgroundColor: variant.color }} /><span className="sr-only">{variant.name}</span>
        </label>)}
      </fieldset><p className="finish-name">{finish.name}</p><p className="finish-description">{finish.description}</p></section>
      <section className="intention-section"><label className="section-label" htmlFor="intention">Votre intention</label><textarea id="intention" value={project.settings.intention} onChange={(e) => onSettings({ ...project.settings, intention: e.target.value })} rows={4} maxLength={2000} placeholder="Décrivez la forme, la matière, l’ambiance…" /></section>
      <button className="button button-primary w-full" onClick={() => onGenerate("render")} disabled={busy || Boolean(active) || !project.sketch}><Sparkles size={17} />{active?.kind === "render" ? "Génération en cours…" : "Générer un rendu local"}</button>
      <button className="text-button analyse-button" onClick={() => onGenerate("analysis")} disabled={busy || Boolean(active) || !project.sketch}>Analyser le croquis avec Qwen<ArrowRight size={15} /></button>
      {analysis?.result && <details className="analysis-result" open><summary>Lecture du croquis · à vérifier</summary><p>{analysis.result.description}</p>{analysis.result.points_a_verifier.map((point, i) => <p key={i}>• {point}</p>)}<p>{analysis.result.cotes_lisibles.length ? analysis.result.cotes_lisibles.join(", ") : "Aucune cote lisible. Saisissez vos dimensions en fabrication."}</p></details>}
      <div className="inspector-actions">
        {validated && <p className="validation-status"><Check size={16} />Ce rendu est retenu</p>}
        {selected && !matching && <><p className="body-note">Ce rendu utilise d’autres réglages{selected.sketch.id !== project.sketch?.id ? " et un ancien croquis" : ""}.</p>{selected.sketch.id === project.sketch?.id && <button className="text-button" onClick={() => onSettings(selected.settings)}>Reprendre ses réglages</button>}</>}
        <button className="button button-outline w-full" disabled={busy || !selected || !matching} onClick={() => validated ? onContinue() : onValidate(selected!.id)}>{validated ? "Continuer vers la 3D" : "Valider ce rendu"}<ArrowRight size={18} /></button>
        <button className="text-button" onClick={onShowSketch}>Voir le croquis de départ<ArrowRight size={15} /></button>
      </div>
    </aside>
  </div>;
}
