import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import type { ProjectRow } from "../api";
import { api } from "../api";
import { dayAndYear } from "../project";
import { Empty, Loading, Page, plural, Problem, Status } from "../ui";

const LEVEL = { high: "bad", medium: "warn", low: "muted" } as const;

function Card({ row }: { row: ProjectRow }) {
  const share = row.tasks ? row.done / row.tasks : 0;
  return (
    <li className="panel project">
      <div className="block-head">
        <div>
          <h2><Link to={`/projects/${row.id}`}>{row.name}</Link></h2>
          <p className="muted">{row.client}{row.example === 1 && ", example"}</p>
        </div>
        {row.state === "ready" && <Status tone={row.version ? (row.changed ? "warn" : "good") : "info"}>{row.version ? (row.changed ? `Changed since version ${row.version}` : `Version ${row.version} approved`) : "Draft, not approved"}</Status>}
      </div>
      {row.state === "reading" && <p role="status">The AI is reading the brief</p>}
      {row.state === "failed" && <Status tone="bad">{row.problem}</Status>}
      {row.state === "ready" && (
        <>
          <div className="thread" style={{ "--share": `${share * 100}%` } as React.CSSProperties} aria-hidden="true" />
          <dl className="facts">
            <div><dt>Tasks done</dt><dd>{row.done} of {row.tasks}</dd></div>
            <div><dt>Forecast finish</dt><dd>{dayAndYear(row.forecast) || "None"}</dd></div>
            <div><dt>Promised date</dt><dd>{dayAndYear(row.promised) || "None"}</dd></div>
            <div><dt>Open questions</dt><dd>{row.questions}</dd></div>
          </dl>
          {row.risks.length > 0 && (
            <ul className="risks">
              {row.risks.map((risk) => <li key={risk.title}><Status tone={LEVEL[risk.level]}>{risk.title}</Status><small>{risk.why}</small></li>)}
              {row.risk_count > row.risks.length && <li><Link to={`/projects/${row.id}/schedule`}>{plural(row.risk_count - row.risks.length, "more risk")}</Link></li>}
            </ul>
          )}
        </>
      )}
    </li>
  );
}

export function Projects() {
  const query = useQuery({ queryKey: ["projects"], queryFn: api.projects, refetchInterval: (state) => (state.state.data?.some((row) => row.state === "reading") ? 1500 : false) });
  return (
    <Page title="Projects" lead="Each plan is tied to the client's own words. Anything the client didn't say stays a question." actions={<Link className="button primary" to="/new">New project</Link>}>
      {query.error && <Problem error={query.error} retry={() => query.refetch()} />}
      {query.isPending && <Loading what="projects" />}
      {query.data?.length === 0 && <Empty title="No projects yet"><p>Paste a client brief and get a first plan to check.</p><Link className="button" to="/new">New project</Link></Empty>}
      <ul className="projects">{query.data?.map((row) => <Card key={row.id} row={row} />)}</ul>
    </Page>
  );
}
