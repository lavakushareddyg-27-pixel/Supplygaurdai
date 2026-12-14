"use client";

import { useState, type FormEvent } from "react";
import { BookOpen, FileUp, Search } from "lucide-react";
import { useCatalog } from "@/components/catalog/use-catalog";
import { catalogRequest } from "@/lib/catalog";
import { Sources, type Source } from "./sources";

const kinds = { contract: "Supplier contract", policy: "Procurement policy", agreement: "Delivery agreement" };
type Library = {
  suppliers: { id: number; name: string; synthetic: boolean }[];
  documents: { id: number; title: string; kind: keyof typeof kinds; supplier_id: number | null;
    synthetic: boolean; allow_groq: boolean; chunk_count: number }[];
};
type Result = { sources: Source[]; provider: string; answer: string | null; citations: string[] };

function encode(file: File) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1]);
    reader.onerror = () => reject(new Error("Unable to read this file."));
    reader.readAsDataURL(file);
  });
}

export function Documents() {
  const { data, reload, error } = useCatalog<Library>("documents");
  const [upload, setUpload] = useState(false);
  const [scope, setScope] = useState("");
  const [synthetic, setSynthetic] = useState(false);
  const [result, setResult] = useState<Result>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [issue, setIssue] = useState("");
  const supplier = data?.suppliers.find(s => s.id === Number(scope));
  const filters = { supplier_id: supplier?.id ?? null, synthetic: supplier?.synthetic ?? synthetic };
  const documents = data?.documents.filter(d => d.synthetic === filters.synthetic &&
    (d.supplier_id === null || d.supplier_id === filters.supplier_id));

  function clear() {
    setIssue(""); setResult(undefined); setNotice("");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    clear();
    setBusy(true);
    try {
      const kind = fields.get("kind") || null;
      if (upload) {
        const file = fields.get("file") as File;
        if (file.size > 3145728) throw new Error("Choose a file up to 3 MiB.");
        const saved = await catalogRequest<{chunk_count:number}>("documents", "POST", {
          ...filters, title: fields.get("title"), kind, extension: file.name.split(".").pop()?.toLowerCase(),
          content: await encode(file), allow_groq: fields.has("allow"),
        });
        setUpload(false);
        setNotice("Document indexed · " + saved.chunk_count + " passages");
        reload();
      } else {
        setResult(await catalogRequest<Result>("documents/ask", "POST", {
          ...filters, question: fields.get("question"), kind, use_groq: fields.has("ask"),
        }));
      }
    } catch (err) { setIssue(err instanceof Error ? err.message : "Request failed."); }
    finally { setBusy(false); }
  }

  async function archive(id: number) {
    if (!window.confirm("Remove this document from active retrieval? Saved reviews retain their evidence.")) return;
    clear();
    setBusy(true);
    try {
      await catalogRequest("documents/" + id, "DELETE");
      setNotice("Document archived.");
      reload();
    } catch { setIssue("Archive failed. Refresh and retry."); }
    finally { setBusy(false); }
  }

  return <div className="library">
    <header><h1>Documents</h1>
      <button disabled={busy} onClick={() => { clear(); setUpload(!upload); }}>
        {upload ? <Search size={16}/> : <FileUp size={16}/>}{upload ? "Search documents" : "Add document"}
      </button>
    </header>
    {error ? <p role="alert">{error} <button onClick={reload}>Retry</button></p> :
      !data ? <p role="status">Loading library…</p> :
      <div className="library-grid">
        <div>
          <section className="surface">
            <h2>{upload ? "Index a document" : "Ask your documents"}</h2>
            <form key={String(upload)} onSubmit={submit} onChange={clear}>
              <fieldset disabled={busy}>
                <label>Supplier scope<select value={scope} onChange={e => setScope(e.target.value)}>
                  <option value="">Organization policies only</option>
                  {data.suppliers.map(s => <option key={s.id} value={s.id}>{s.name}{s.synthetic && " · Synthetic"}</option>)}
                </select></label>
                {!supplier && <label className="check"><input type="checkbox" checked={synthetic}
                  onChange={e => setSynthetic(e.target.checked)}/>Synthetic policies</label>}
                <label>Document type<select name="kind" key={scope} required={upload}>
                  {!upload && <option value="">All types</option>}
                  {Object.entries(kinds).filter(([id]) => supplier || id === "policy").map(([id, label]) =>
                    <option key={id} value={id}>{label}</option>)}
                </select></label>
                {upload ? <>
                  <label>Document title<input required name="title" maxLength={160}/></label>
                  <label>File · PDF, DOCX, TXT or MD · 3 MiB max<input required type="file" name="file" accept=".pdf,.docx,.txt,.md"/></label>
                  <label className="check"><input type="checkbox" name="allow"/>Allow matching excerpts to be sent to Groq for questions and agent reviews.</label>
                  <p>Active documents are visible to procurement managers and administrators.</p>
                </> : <>
                  <label>Question<textarea name="question" required minLength={2} maxLength={500}
                    placeholder="What notice is required for a delivery delay?"/></label>
                  <label className="check"><input type="checkbox" name="ask"/>Send my question and Groq-enabled excerpts to Groq for a cited answer.</label>
                </>}
                <button type="submit">{busy ? "Working…" : upload ? "Index document" : "Search"}</button>
              </fieldset>
            </form>
            {notice && <p role="status">{notice}</p>}
            {issue && <p role="alert">{issue}</p>}
          </section>
          {result && <section className="surface" aria-live="polite">
            <h2>{result.answer ? "Groq answer" : "Local search"}</h2>
            <p>{result.answer ?? (result.sources.length ? "Review the matching passages below." :
              "No matching passages in this scope. Try another question or select a supplier.")}</p>
            {result.answer && <strong>Sources {result.citations.join(", ")}</strong>}
            <Sources sources={result.sources} citations={result.citations}/>
          </section>}
        </div>
        <section className="surface">
          <h2><BookOpen size={18}/>Active documents · {documents?.length}</h2>
          {!documents?.length && <p>No documents in this scope. Select a supplier to include its contracts and delivery agreements.</p>}
          {documents?.map(doc => <article key={doc.id}>
            <strong>{doc.title}</strong>
            <p>#{doc.id} · {kinds[doc.kind]} · {doc.chunk_count} passages</p>
            <small>{doc.supplier_id ? "Supplier" : "Organization"} · {doc.allow_groq ? "Groq enabled" : "Local only"}{doc.synthetic && " · Synthetic"}</small>
            <button disabled={busy} onClick={() => archive(doc.id)}>Archive</button>
          </article>)}
        </section>
      </div>}
  </div>;
}
