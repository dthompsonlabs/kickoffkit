import type { FormEvent } from "react";
import { useEffect, useRef, useState } from "react";
import type { Moved, Project, Task, TaskStatus } from "../api";
import { day, dayAndYear, useChange, useProject } from "../project";
import { TaskDialog } from "../TaskDialog";
import { plural, Problem, Status } from "../ui";

const STATES: Record<TaskStatus, string> = { todo: "Not started", doing: "In progress", blocked: "Blocked", done: "Done" };
const LEVEL = { high: "bad", medium: "warn", low: "muted" } as const;
const DAY = 86_400_000;
const stamp = (value: string) => Date.parse(`${value}T00:00:00Z`);

function Dates({ data, onMoved }: { data: Project; onMoved: (moved: Moved) => void }) {
  const { project } = data;
  const [start, setStart] = useState(project.start);
  const [promised, setPromised] = useState(project.promised);
  const [off, setOff] = useState("");
  const adding = useRef<HTMLInputElement>(null);
  useEffect(() => { setStart(project.start); setPromised(project.promised); }, [project.start, project.promised]);
  const change = useChange(data, (moved) => { setOff(""); adding.current?.focus(); onMoved(moved); });
  const save = (holidays: string[]) => change.mutate({ path: "dates", body: { start, promised: promised || null, holidays } });
  return (
    <details className="panel dates">
      <summary>Dates and days off</summary>
      <form className="toolbar" onSubmit={(event: FormEvent) => { event.preventDefault(); save(off ? [...project.holidays, off] : project.holidays); }}>
        <label>Start date<input type="date" required value={start} onChange={(event) => setStart(event.target.value)} /></label>
        <label>Date promised to the client<input type="date" value={promised} onChange={(event) => setPromised(event.target.value)} /></label>
        <label>Add a day off<input ref={adding} type="date" value={off} onChange={(event) => setOff(event.target.value)} /></label>
        <button disabled={change.isPending}>Save dates</button>
      </form>
      {project.holidays.length > 0 && (
        <ul className="actions">
          {project.holidays.map((item) => <li key={item}><button type="button" onClick={() => save(project.holidays.filter((other) => other !== item))}>{dayAndYear(item)}<span aria-hidden="true">×</span><span className="hidden">, remove day off</span></button></li>)}
        </ul>
      )}
      {change.error && <Problem error={change.error} />}
    </details>
  );
}

function Bars({ data, tasks, onEdit }: { data: Project; tasks: Task[]; onEdit: (task: Task) => void }) {
  const change = useChange(data);
  const from = Math.min(...tasks.map((task) => stamp(task.start)));
  const to = Math.max(...tasks.map((task) => stamp(task.finish)), data.project.promised ? stamp(data.project.promised) : 0) + DAY;
  const at = (time: number) => `${((time - from) / (to - from)) * 100}%`;
  const now = Date.now() - new Date().getTimezoneOffset() * 60_000;
  const every = Math.max(1, Math.ceil((to - from) / (7 * DAY) / 6)) * 7 * DAY;
  const weeks = Array.from({ length: Math.ceil((to - from) / every) }, (_, index) => from + index * every);
  return (
    <div className="chart">
      <div className="scale" aria-hidden="true">
        {weeks.map((week) => <span key={week} style={{ left: at(week) }}>{day(new Date(week).toISOString().slice(0, 10))}</span>)}
      </div>
      {change.error && <Problem error={change.error} />}
      <ol className="bars">
        {tasks.map((task) => (
          <li key={task.id}>
            <div className="about">
              <button type="button" className="link" onClick={() => onEdit(task)}>{task.title}</button>
              <small>{day(task.start)} to {day(task.finish)}, {plural(task.days, "day")}{task.owner && `, ${task.owner}`}</small>
              {task.critical && <small className="critical">Moves the finish date</small>}
            </div>
            <label className="state">
              <span className="hidden">Status of {task.title}</span>
              <select value={task.status} disabled={change.isPending} onChange={(event) => change.mutate({ path: `tasks/${task.id}/status`, body: { status: event.target.value } })}>
                {Object.entries(STATES).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
            </label>
            <div className="lane" aria-hidden="true">
              {now > from && now < to && <i className="now" style={{ left: at(now) }} />}
              {data.project.promised && <i className="promise" style={{ left: at(stamp(data.project.promised) + DAY) }} />}
              <b className={`bar ${task.status}${task.critical ? " key" : ""}`} style={{ left: at(stamp(task.start)), width: `${((stamp(task.finish) + DAY - stamp(task.start)) / (to - from)) * 100}%` }} />
            </div>
          </li>
        ))}
      </ol>
      <p className="legend muted small" aria-hidden="true">
        <span><b className="bar key" />Moves the finish date</span><span><b className="bar" />Has room to slip</span><span><b className="bar done" />Done</span><span><b className="bar blocked" />Blocked</span>
        <span><i className="now" />Today</span>{data.project.promised && <span><i className="promise" />Promised</span>}
      </p>
    </div>
  );
}

export function Schedule() {
  const data = useProject();
  const [editing, setEditing] = useState<Task | "new" | null>(null);
  const [moved, setMoved] = useState<Moved | null>(null);
  const tasks = data.tasks.filter((task) => task.state === "in");
  return (
    <>
      <dl className="facts wide">
        <div><dt>Forecast finish</dt><dd>{dayAndYear(data.forecast) || "None"}<small>Worked out from the estimates</small></dd></div>
        <div><dt>Promised date</dt><dd>{dayAndYear(data.project.promised) || "None"}<small>Only you can set this</small></dd></div>
      </dl>
      {moved && (
        <div className="notice" role="status">
          <div>
            <p><strong>{moved.moved.length ? `${plural(moved.moved.length, "task")} moved` : "No dates moved"}</strong></p>
            {moved.moved.length > 0 && <ul className="bullets">{moved.moved.map((item, index) => <li key={index}>{item.title}: {day(item.from)} → {day(item.to)}</li>)}</ul>}
          </div>
          <button type="button" className="quiet" onClick={() => setMoved(null)}>Hide</button>
        </div>
      )}
      <div className="block-head"><h2>Tasks</h2><button type="button" onClick={() => setEditing("new")}>Add a task</button></div>
      {tasks.length > 0 ? <Bars data={data} tasks={tasks} onEdit={setEditing} /> : <p className="muted">There are no tasks in the plan yet.</p>}
      <Dates data={data} onMoved={setMoved} />
      <section className="block">
        <h2>Risks</h2>
        {data.risks.length === 0 ? <p className="muted">None found.</p> : (
          <ul className="rows risks">{data.risks.map((risk, index) => <li key={index}><Status tone={LEVEL[risk.level]}>{risk.title}</Status><small>{risk.why}</small></li>)}</ul>
        )}
        <p className="muted small">Risks come from written rules, not from AI.</p>
      </section>
      {editing && <TaskDialog data={data} task={editing === "new" ? null : editing} onClose={() => setEditing(null)} onMoved={setMoved} />}
    </>
  );
}
