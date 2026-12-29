import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import { useProject } from "../project";
import { Loading, Problem } from "../ui";

const plain = (text: string) => text.replace(/\\(.)/g, "$1");

/** The report uses only headings, lists and paragraphs, so that is all this shows. */
function Sheet({ text }: { text: string }) {
  const blocks = text.trim().split("\n\n");
  return (
    <article className="sheet">
      {blocks.map((block, index) => {
        if (block.startsWith("# ")) return <h2 key={index} className="sheet-title">{plain(block.slice(2))}</h2>;
        if (block.startsWith("## ")) return <h3 key={index}>{plain(block.slice(3))}</h3>;
        if (block.startsWith("- ")) return <ul key={index} className="bullets">{block.split("\n").map((line, row) => <li key={row}>{plain(line.slice(2))}</li>)}</ul>;
        return <p key={index}>{plain(block)}</p>;
      })}
    </article>
  );
}

export function Report() {
  const { project } = useProject();
  const query = useQuery({ queryKey: ["report", project.id, project.revision], queryFn: () => api.report(project.id), staleTime: 0 });
  return (
    <>
      <div className="block-head">
        <p className="muted lead-in">Every number here is counted from the plan. AI writes none of it.</p>
        <div className="actions">
          <a className="button" href={`/api/projects/${project.id}/plan.csv`} download>Download the plan (CSV)</a>
          <a className="button primary" href={`/api/projects/${project.id}/report.md`} download>Download the report</a>
        </div>
      </div>
      {query.error && <Problem error={query.error} retry={() => query.refetch()} />}
      {query.isPending && <Loading what="the report" />}
      {query.data && <Sheet text={query.data} />}
    </>
  );
}
