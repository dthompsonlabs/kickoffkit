import { useState } from "react";
import type { Project, Question } from "../api";
import { useChange, useProject } from "../project";
import { Problem } from "../ui";

function Row({ data, item }: { data: Project; item: Question }) {
  const [writing, setWriting] = useState(false);
  const [answer, setAnswer] = useState(item.origin === "person" ? item.answer : "");
  const change = useChange(data, () => setWriting(false));
  const save = (value: string) => change.mutate({ path: `questions/${item.id}`, body: { answer: value } });
  return (
    <li>
      <h3>{item.text}</h3>
      {item.state === "answered" && (item.places.length ? <><q>{item.answer}</q><small>From the brief</small></> : <><p>{item.answer}</p><small>Added by you</small></>)}
      {change.error && <Problem error={change.error} />}
      {writing ? (
        <form className="form" onSubmit={(event) => { event.preventDefault(); save(answer); }}>
          <label>What the client said<textarea required maxLength={1000} value={answer} onChange={(event) => setAnswer(event.target.value)} /></label>
          <div className="actions"><button className="primary" disabled={change.isPending}>Save answer</button><button type="button" onClick={() => setWriting(false)}>Cancel</button></div>
        </form>
      ) : (
        <div className="actions">
          <button type="button" onClick={() => setWriting(true)}>{item.state === "open" ? "Add the answer" : "Change the answer"}<span className="hidden">: {item.text}</span></button>
          {item.state === "answered" && <button type="button" className="quiet" disabled={change.isPending} onClick={() => save("")}>Ask again<span className="hidden">: {item.text}</span></button>}
        </div>
      )}
    </li>
  );
}

export function Questions() {
  const data = useProject();
  const [copied, setCopied] = useState("");
  const open = data.questions.filter((item) => item.state === "open");
  const answered = data.questions.filter((item) => item.state === "answered");
  const email = `Hi,\n\nBefore we start on ${data.project.name}, could you help me with ${open.length === 1 ? "this question" : "these questions"}?\n\n${open.map((item, index) => `${index + 1}. ${item.text}`).join("\n")}\n\nThank you`;
  const copy = () => navigator.clipboard.writeText(email).then(() => setCopied("Copied"), () => setCopied("Your browser blocked copying. Select the text below instead."));
  return (
    <>
      <section>
        <div className="block-head">
          <h2>To ask the client</h2>
          {open.length > 0 && <div className="actions"><span role="status">{copied}</span><button type="button" className="primary" onClick={copy}>Copy as an email</button></div>}
        </div>
        <p className="muted lead-in">KickoffKit checks each brief for eight answers a project needs. These weren't found, so nothing was guessed.</p>
        {open.length === 0 ? <p>Every question has an answer.</p> : (
          <>
            <ul className="rows asks">{open.map((item) => <Row key={item.id} data={data} item={item} />)}</ul>
            <details className="email"><summary>See the email</summary><p className="letter panel">{email}</p></details>
          </>
        )}
      </section>
      {answered.length > 0 && <section className="block"><h2>Answered</h2><ul className="rows asks">{answered.map((item) => <Row key={item.id} data={data} item={item} />)}</ul></section>}
    </>
  );
}
