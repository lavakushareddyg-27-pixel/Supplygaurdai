import "./documents.css";

export type Source = {
  id: number; title: string; kind: string; passage: number; page: number | null;
  text: string; allow_groq: boolean;
};

export function Sources({ sources, citations = [] }: { sources?: Source[]; citations?: string[] }) {
  if (!sources?.length) return null;
  return <div className="doc-sources">
    <strong>Source passages</strong>
    {sources.map((source, i) => {
      const ref = "S" + (i + 1);
      return <details key={source.id + "-" + source.passage} open={citations.includes(ref)}>
        <summary>[{ref}] {source.title} · {source.page && "p. " + source.page + " · "}Passage {source.passage}</summary>
        <small>Document #{source.id} · {source.kind} · {source.allow_groq ? "Groq enabled" : "Local only"}</small>
        <blockquote>{source.text}</blockquote>
      </details>;
    })}
  </div>;
}
