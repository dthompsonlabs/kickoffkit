import type { FormEvent } from "react";
import { useState } from "react";
import type { Moved, Project, Task } from "./api";
import { useChange } from "./project";
import { Dialog, Problem } from "./ui";

export function TaskDialog({ data, task, onClose, onMoved }: { data: Project; task: Task | null; onClose: () => void; onMoved?: (moved: Moved) => void }) {
  const [title, setTitle] = useState(task?.title ?? "");
  const [days, setDays] = useState(String(task?.days ?? 1));
  const [owner, setOwner] = useState(task?.owner ?? "");
  const [needs, setNeeds] = useState(new Set(task?.needs ?? []));
  const [opened] = useState(data); // a save names the plan you were looking at, so it can't overwrite a newer one
  const change = useChange(opened, (moved) => { onMoved?.(moved); onClose(); });
  const others = data.tasks.filter((item) => item.state === "in" && item.id !== task?.id);
  const toggle = (id: string) => { const next = new Set(needs); if (!next.delete(id)) next.add(id); setNeeds(next); };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const body = { title, days: Number(days), owner, needs: [...needs] };
    change.mutate(task ? { path: `tasks/${task.id}`, body } : { path: "tasks", body, method: "POST" });
  };
  return (
    <Dialog title={task ? "Edit task" : "Add a task"} onClose={onClose}>
      <form className="form" onSubmit={submit}>
        <label>Task<input value={title} required maxLength={200} onChange={(event) => setTitle(event.target.value)} /></label>
        <label>Working days<input type="number" min={1} max={200} value={days} required onChange={(event) => setDays(event.target.value)} /></label>
        <label>Owner<input value={owner} maxLength={100} onChange={(event) => setOwner(event.target.value)} /></label>
        {others.length > 0 && (
          <fieldset>
            <legend>Waits for</legend>
            {others.map((item) => <label key={item.id} className="check"><input type="checkbox" checked={needs.has(item.id)} onChange={() => toggle(item.id)} />{item.title}</label>)}
          </fieldset>
        )}
        {change.error && <Problem error={change.error} />}
        <div className="actions"><button className="primary" disabled={change.isPending}>Save task</button></div>
      </form>
    </Dialog>
  );
}
