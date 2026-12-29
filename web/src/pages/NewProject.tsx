import { useMutation, useQuery } from "@tanstack/react-query";
import type { FormEvent } from "react";
import { useState } from "react";
import { useNavigate } from "react-router";
import { api } from "../api";
import { readFile } from "../http";
import { ModelPicker, NeedsModel, options, split } from "../ModelPicker";
import { Page, Problem } from "../ui";

const local = new Date(Date.now() - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 10);

export function NewProject() {
  const navigate = useNavigate();
  const about = useQuery({ queryKey: ["about"], queryFn: api.about, staleTime: Infinity });
  const models = useQuery({ queryKey: ["models"], queryFn: api.models });
  const [name, setName] = useState("");
  const [client, setClient] = useState("");
  const [start, setStart] = useState(local);
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [model, setModel] = useState("");
  const opened = { onSuccess: ({ id }: { id: string }) => navigate(`/projects/${id}`) };
  const example = useMutation({ mutationFn: api.example, ...opened });
  const add = useMutation({
    mutationFn: async () => {
      const sent = file ? await readFile(file) : null;
      return api.add({ name, client, start, ...(sent ? { file: sent.content, file_name: sent.name } : { text }), ...split(model) });
    },
    ...opened,
  });
  const servers = models.data ?? [];
  const error = about.error ?? example.error ?? add.error;
  return (
    <Page title="New project" lead="Paste a brief, an email or call notes. The AI drafts a plan, and code checks every quote against the text.">
      {error && <Problem error={error} />}
      {about.data && (
        <section className="panel try">
          <div><h2>Try an example</h2><p className="muted">Uses replies recorded from {about.data.recorded.model} on {about.data.recorded.date}, so no AI model is needed.</p></div>
          <div className="actions">{about.data.examples.map((item) => <button key={item.index} type="button" disabled={example.isPending} onClick={() => example.mutate(item.index)}>{item.name}</button>)}</div>
        </section>
      )}
      <section className="block">
        <h2>Use your own</h2>
        {models.data && options(servers).length === 0 ? <NeedsModel /> : (
          <form className="form" onSubmit={(event: FormEvent) => { event.preventDefault(); add.mutate(); }}>
            <label>Project name<input value={name} required maxLength={200} onChange={(event) => setName(event.target.value)} /></label>
            <label>Client<input value={client} required maxLength={200} onChange={(event) => setClient(event.target.value)} /></label>
            <label>Start date<input type="date" value={start} required onChange={(event) => setStart(event.target.value)} /></label>
            <label>Brief as a file (.pdf, .txt or .md)<input type="file" accept=".pdf,.txt,.md" onChange={(event) => setFile(event.target.files?.[0] ?? null)} /></label>
            {!file && <label>Or paste the brief<textarea rows={12} value={text} required maxLength={60000} onChange={(event) => setText(event.target.value)} /></label>}
            <ModelPicker servers={servers} value={model} onChange={setModel} />
            <div className="actions"><button className="primary" disabled={add.isPending}>Draft the plan</button></div>
          </form>
        )}
      </section>
    </Page>
  );
}
