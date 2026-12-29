import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type { Meeting, Project, Suggestion } from "../api";
import { api } from "../api";
import { ModelPicker, NeedsModel, options, split } from "../ModelPicker";
import { useChange, useProject } from "../project";
import { Dialog, Empty, Loading, plural, Problem, Status, when } from "../ui";

function heading(item: Suggestion): string {
  if (item.kind === "new_task") return `Add a task: ${item.text}`;
  if (item.kind === "estimate") return `${item.task}: ${plural(item.days_now, "day")} → ${plural(item.days, "day")}`;
  return `${item.task}: ${item.kind === "done" ? "done" : "blocked"}`;
}

function Row({ data, item }: { data: Project; item: Suggestion }) {
  const change = useChange(data);
  const decide = (accept: boolean) => change.mutate({ path: `suggestions/${item.id}`, body: { accept }, method: "POST" });
  return (
    <li className={item.state}>
      <h3>{heading(item)}</h3>
      <q>{item.quote}</q>
      {item.state === "waiting" && item.like && <Status tone="warn">This may be the same as "{item.like}"</Status>}
      {change.error && <Problem error={change.error} />}
      {item.state === "waiting" ? (
        <div className="actions">
          <button type="button" className="primary" disabled={change.isPending} onClick={() => decide(true)}>Accept<span className="hidden">: {heading(item)}</span></button>
          <button type="button" disabled={change.isPending} onClick={() => decide(false)}>Refuse<span className="hidden">: {heading(item)}</span></button>
        </div>
      ) : <Status tone={item.state === "accepted" ? "good" : "muted"}>{item.state === "accepted" ? "Accepted" : "Refused"}</Status>}
    </li>
  );
}

function Notes({ data, meeting }: { data: Project; meeting: Meeting }) {
  return (
    <section className="block meeting">
      <div className="block-head"><h2>{meeting.title}</h2><small>{when(meeting.at)}</small></div>
      {meeting.state === "reading" && <p role="status">The AI is reading the notes</p>}
      {meeting.state === "failed" && <Status tone="bad">{meeting.problem}</Status>}
      {meeting.state === "ready" && meeting.suggestions.length === 0 && <p>The notes change nothing in the plan.</p>}
      {meeting.suggestions.length > 0 && <ul className="rows asks">{meeting.suggestions.map((item) => <Row key={item.id} data={data} item={item} />)}</ul>}
      <details><summary>Read the notes</summary><p className="letter panel">{meeting.notes}</p></details>
    </section>
  );
}

function AddNotes({ id, onClose }: { id: string; onClose: () => void }) {
  const client = useQueryClient();
  const models = useQuery({ queryKey: ["models"], queryFn: api.models });
  const [title, setTitle] = useState("");
  const [notes, setNotes] = useState("");
  const [model, setModel] = useState("");
  const add = useMutation({ mutationFn: () => api.addMeeting(id, { title, notes, ...split(model) }), onSuccess: () => { client.invalidateQueries({ queryKey: ["meetings", id] }); onClose(); } });
  const servers = models.data ?? [];
  return (
    <Dialog title="Add meeting notes" onClose={onClose}>
      {options(servers).length === 0 ? <NeedsModel /> : (
        <form className="form" onSubmit={(event) => { event.preventDefault(); add.mutate(); }}>
          <label>Meeting<input value={title} required maxLength={200} onChange={(event) => setTitle(event.target.value)} /></label>
          <label>Notes or transcript<textarea rows={10} value={notes} required maxLength={30000} onChange={(event) => setNotes(event.target.value)} /></label>
          <ModelPicker servers={servers} value={model} onChange={setModel} />
          {add.error && <Problem error={add.error} />}
          <div className="actions"><button className="primary" disabled={add.isPending}>Find changes</button></div>
        </form>
      )}
    </Dialog>
  );
}

export function Meetings() {
  const data = useProject();
  const { id } = data.project;
  const [adding, setAdding] = useState(false);
  const query = useQuery({ queryKey: ["meetings", id], queryFn: () => api.meetings(id), refetchInterval: (state) => (state.state.data?.some((item) => item.state === "reading") ? 1000 : false) });
  return (
    <>
      <div className="block-head">
        <p className="muted lead-in">The AI suggests changes from your notes. Each one quotes the notes, and nothing changes until you accept it.</p>
        <button type="button" className="primary" onClick={() => setAdding(true)}>Add notes</button>
      </div>
      {query.error && <Problem error={query.error} retry={() => query.refetch()} />}
      {query.isPending && <Loading what="meeting notes" />}
      {query.data?.length === 0 && <Empty title="No meeting notes yet"><p>Paste notes or a transcript to find what should change in the plan.</p></Empty>}
      {query.data?.map((meeting) => <Notes key={meeting.id} data={data} meeting={meeting} />)}
      {adding && <AddNotes id={id} onClose={() => setAdding(false)} />}
    </>
  );
}
