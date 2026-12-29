import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { NavLink, Outlet, useNavigate, useParams } from "react-router";
import type { Project } from "../api";
import { api } from "../api";
import { ModelPicker, NeedsModel, options, split } from "../ModelPicker";
import { Dialog, Loading, Page, Problem } from "../ui";

function Failed({ data }: { data: Project }) {
  const client = useQueryClient();
  const models = useQuery({ queryKey: ["models"], queryFn: api.models });
  const [model, setModel] = useState("");
  const again = useMutation({ mutationFn: () => api.readAgain(data.project.id, split(model)), onSettled: () => client.invalidateQueries() });
  const servers = models.data ?? [];
  return (
    <>
      <div className="notice bad" role="alert"><p>{data.project.problem}</p></div>
      {options(servers).length === 0 ? <NeedsModel /> : (
        <form className="form" onSubmit={(event) => { event.preventDefault(); again.mutate(); }}>
          <ModelPicker servers={servers} value={model} onChange={setModel} />
          <div className="actions"><button className="primary" disabled={again.isPending}>Read the brief again</button></div>
        </form>
      )}
      {again.error && <Problem error={again.error} />}
    </>
  );
}

function Remove({ data, onClose }: { data: Project; onClose: () => void }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const { id, name } = data.project;
  const remove = useMutation({
    mutationFn: () => api.remove(id),
    onSuccess: () => { client.removeQueries({ queryKey: ["project", id] }); client.invalidateQueries({ queryKey: ["projects"] }); navigate("/"); },
  });
  return (
    <Dialog title={`Delete ${name}?`} onClose={onClose}>
      <p>This removes the brief, the plan, every version and all meeting notes. You can't undo it.</p>
      {remove.error && <Problem error={remove.error} />}
      <div className="actions"><button type="button" className="danger" disabled={remove.isPending} onClick={() => remove.mutate()}>Delete project</button></div>
    </Dialog>
  );
}

/** The heading and tabs shared by every page of one project. */
export function ProjectFrame() {
  const { id = "" } = useParams();
  const [removing, setRemoving] = useState(false);
  const query = useQuery({ queryKey: ["project", id], queryFn: () => api.project(id), refetchInterval: (state) => (state.state.data?.project.state === "reading" ? 1000 : false) });
  if (query.error && !query.data) return <Page title="Project"><Problem error={query.error} retry={() => query.refetch()} /></Page>;
  if (!query.data) return <Page title="Project"><Loading what="the project" /></Page>;
  const data = query.data;
  const { project } = data;
  const open = data.questions.filter((item) => item.state === "open").length;
  const tabs = [
    { to: "", label: "Brief and plan" }, { to: "schedule", label: "Schedule" }, { to: "questions", label: open ? `Questions (${open})` : "Questions" },
    { to: "meetings", label: "Meeting notes" }, { to: "report", label: "Status report" },
  ];
  return (
    <Page title={project.name} lead={project.client} actions={<button type="button" className="quiet" onClick={() => setRemoving(true)}>Delete project</button>}>
      {project.state === "reading" && <p className="loading" role="status">The AI is reading the brief. This can take a minute.</p>}
      {project.state === "failed" && <Failed data={data} />}
      {project.state === "ready" && (
        <>
          <nav className="tabs" aria-label={project.name}>{tabs.map((tab) => <NavLink key={tab.to} to={tab.to} end>{tab.label}</NavLink>)}</nav>
          <Outlet context={data} />
        </>
      )}
      {removing && <Remove data={data} onClose={() => setRemoving(false)} />}
    </Page>
  );
}
