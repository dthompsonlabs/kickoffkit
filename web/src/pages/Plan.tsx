import { useMemo, useState } from "react";
import type { Item, Project, Requirement, Task } from "../api";
import { Brief } from "../Brief";
import { dayAndYear, useChange, useProject } from "../project";
import { TaskDialog } from "../TaskDialog";
import { plural, Problem, Status, when } from "../ui";

const ORIGIN = { brief: "", person: "Added by you", meeting: "From a meeting" };
type Kind = "task" | "requirement";

function Card({ item, title, detail, chosen, onChoose, onPlace, onEdit }: {
  item: Item; title: string; detail?: string; chosen: boolean; onChoose: () => void; onPlace: (include: boolean) => void; onEdit?: () => void;
}) {
  return (
    <li className={`item ${item.state}${chosen ? " chosen" : ""}`} id={`item-${item.id}`}>
      <button type="button" className="pick" aria-pressed={chosen} onClick={onChoose}>
        <span>{title}</span>
        {detail && <small>{detail}</small>}
        {ORIGIN[item.origin] && <small>{ORIGIN[item.origin]}</small>}
        {item.state === "unproven" && <Status tone="warn">{item.places.length ? "Looks like an order to an AI" : "Not in the brief"}</Status>}
      </button>
      {chosen && (
        <div className="more">
          {item.places.length > 0 && <q>{item.quote}</q>}
          {item.places.length > 1 && <p className="small">These words appear {item.places.length} times in the brief.</p>}
          {item.places.length === 0 && item.quote && <p className="small">{item.origin === "meeting" ? "From the notes: " : "The AI quoted this, but it isn't in the brief: "}<q>{item.quote}</q></p>}
          <div className="actions">
            {onEdit && item.state === "in" && <button type="button" onClick={onEdit}>Edit</button>}
            {item.state !== "in" && <button type="button" onClick={() => onPlace(true)}>{item.state === "out" ? "Put it back" : "Add it anyway"}</button>}
            {item.state !== "out" && <button type="button" className="quiet" onClick={() => onPlace(false)}>Leave it out</button>}
          </div>
        </div>
      )}
    </li>
  );
}

function Approval({ data }: { data: Project }) {
  const change = useChange(data);
  const latest = data.versions[0];
  const unproven = [...data.tasks, ...data.requirements].filter((item) => item.state === "unproven").length;
  const fresh = !latest || data.changes.length > 0;
  return (
    <section className="approval" aria-label="Approval">
      <div>
        <strong>{!latest ? "This plan is a draft" : fresh ? `${plural(data.changes.length, "change")} since version ${latest.number}` : `Version ${latest.number} is approved`}</strong>
        <p className="muted small">
          {data.forecast && `Forecast finish ${dayAndYear(data.forecast)}`}
          {unproven > 0 && `. ${plural(unproven, "item")} without a clear source ${unproven === 1 ? "stays" : "stay"} out until you decide`}
        </p>
      </div>
      {fresh && <button type="button" className="primary" disabled={change.isPending} onClick={() => change.mutate({ path: "approve", method: "POST" })}>Approve as version {(latest?.number ?? 0) + 1}</button>}
      {change.error && <Problem error={change.error} />}
      {fresh && latest && <details><summary>What changed</summary><ul className="bullets">{data.changes.map((text) => <li key={text}>{text}</li>)}</ul></details>}
    </section>
  );
}

export function Plan() {
  const data = useProject();
  const [chosen, setChosen] = useState("");
  const [editing, setEditing] = useState<Task | "new" | null>(null);
  const change = useChange(data);
  const { tasks, requirements, project, versions } = data;
  const items = useMemo(() => [...requirements, ...tasks].filter((item) => item.state !== "out"), [requirements, tasks]);
  const left = [...requirements.filter((item) => item.state === "out"), ...tasks.filter((item) => item.state === "out")];
  const names = Object.fromEntries(tasks.map((task) => [task.id, task.title]));
  const pick = (id: string) => setChosen(chosen === id ? "" : id);
  const fromBrief = (id: string) => {
    setChosen(id);
    requestAnimationFrame(() => document.getElementById(`item-${id}`)?.scrollIntoView({ block: "nearest" }));
  };
  const card = (kind: Kind, item: Requirement | Task) => {
    const task = "title" in item ? item : null;
    const detail = task ? [plural(task.days, "day"), task.owner, task.needs.length ? `after ${task.needs.map((id) => names[id]).join(", ")}` : ""].filter(Boolean).join(" · ") : undefined;
    return (
      <Card
        key={item.id} item={item} title={"title" in item ? item.title : item.text} chosen={chosen === item.id} onChoose={() => pick(item.id)}
        onPlace={(include) => change.mutate({ path: `${kind}/${item.id}/include`, body: { include } })}
        {...(detail ? { detail } : {})} {...(task ? { onEdit: () => setEditing(task) } : {})}
      />
    );
  };
  return (
    <>
      <Approval data={data} />
      {change.error && <Problem error={change.error} />}
      <div className="desk">
        <div className="paper">
          <h2>The brief</h2>
          <p className="muted small">Highlighted words are used in the plan. Choose an item to see its words.</p>
          <Brief text={project.brief} items={items} chosen={chosen} onChoose={fromBrief} />
        </div>
        <div className="draft">
          <section>
            <h2>What the client asked for</h2>
            <ul className="items">{requirements.filter((item) => item.state !== "out").map((item) => card("requirement", item))}</ul>
          </section>
          <section>
            <div className="block-head"><h2>Tasks</h2><button type="button" onClick={() => setEditing("new")}>Add a task</button></div>
            <ul className="items">{tasks.filter((item) => item.state !== "out").map((item) => card("task", item))}</ul>
          </section>
          {left.length > 0 && (
            <details>
              <summary>Left out ({left.length})</summary>
              <ul className="items">{left.map((item) => card("title" in item ? "task" : "requirement", item))}</ul>
            </details>
          )}
          {versions.length > 0 && (
            <details>
              <summary>Approved versions ({versions.length})</summary>
              <ol className="versions">
                {versions.map((version) => (
                  <li key={version.number}>
                    <strong>Version {version.number}</strong> <small>{when(version.at)}</small>
                    {version.changes.length > 0 && <ul className="bullets">{version.changes.map((text) => <li key={text}>{text}</li>)}</ul>}
                  </li>
                ))}
              </ol>
            </details>
          )}
        </div>
      </div>
      {editing && <TaskDialog data={data} task={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
    </>
  );
}
