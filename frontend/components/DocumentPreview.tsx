'use client';

import { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, Download } from 'lucide-react';

export type Passage = {
  document_id: string; filename: string; category: string; chunk_id: string;
  chunk_index: number; chunk_count: number; location_type: string;
  location_value: string; total_pages: number; excerpt: string;
};

export async function readJson<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch('/api/backend/' + path, { cache:'no-store', ...options });
  if (response.status === 401) window.location.replace('/login');
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Request failed. Please retry.');
  return data as T;
}

function PdfPage({url, page}: {url: string; page: string}) {
  const [src, setSrc] = useState('');
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    let objectUrl = '';
    async function load() {
      const response = await fetch(url, {signal: controller.signal, cache:'no-store'});
      if (!response.ok) throw new Error();
      const blob = await response.blob();
      if (controller.signal.aborted) return;
      objectUrl = URL.createObjectURL(blob.slice(0, blob.size, 'application/pdf'));
      setSrc(objectUrl);
    }
    load().catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => { controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [url]);
  if (failed) return <p role="alert">PDF unavailable. Try downloading the original.</p>;
  if (!src) return <p>Opening PDF…</p>;
  return <iframe key={page} title="PDF preview" className="h-[60vh] w-full rounded-lg" src={src+'#page='+page}/>;
}

function AskPassage({passage}: {passage: Passage}) {
  const [answer, setAnswer] = useState('');
  const [busy, setBusy] = useState(false);
  const [question, setQuestion] = useState('');
  async function ask(event:React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setAnswer('');
    try {
      const data = await readJson<{answer:string}>('ask', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({question, evidence_chunk_id:passage.chunk_id}),
      });
      setAnswer(data.answer);
    } catch (e) {
      setAnswer((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return <form onSubmit={ask} className="mt-5 border-t pt-4 text-sm">
    <label htmlFor="ask-passage" className="font-medium">Ask about this passage <span className="text-slate-500">[S1]</span></label>
    <div className="mt-2 flex gap-2">
      <input id="ask-passage" value={question} onChange={e=>setQuestion(e.target.value)}
        placeholder="Requires the local LLM" disabled={busy} className="min-w-0 flex-1 rounded-lg border px-3 py-2"/>
      <button disabled={busy || !question.trim()} className="rounded-lg bg-teal-800 px-4 text-white disabled:opacity-50">{busy ? 'Asking…' : 'Ask'}</button>
    </div>
    <p aria-live="polite" className="mt-2 whitespace-pre-wrap leading-6">{answer}</p>
  </form>;
}

function highlight(text: string, query: string) {
  if (!query) return text;
  const index = text.toLowerCase().indexOf(query.toLowerCase());
  if (index < 0) return text;
  const end = index + query.length;
  return <>{text.slice(0, index)}<mark className="rounded bg-amber-200">{text.slice(index, end)}</mark>{text.slice(end)}</>;
}

export default function DocumentPreview({id, initialIndex, query}: {id:string; initialIndex:number; query:string}) {
  const [passage,setPassage] = useState<Passage>();
  const [selector,setSelector] = useState('index='+initialIndex);
  const [error,setError] = useState('');
  const [pdf,setPdf] = useState(false);
  const base = 'doc/'+encodeURIComponent(id);
  const url = '/api/backend/'+base+'/download';
  useEffect(()=>{
    const controller = new AbortController();
    setError('');
    readJson<Passage>(base+'/preview?'+selector, {signal:controller.signal})
      .then(data=>{if (!controller.signal.aborted) setPassage(data);})
      .catch(e=>{if (!controller.signal.aborted) setError(e.message);});
    return ()=>controller.abort();
  },[base,selector]);

  return <section aria-label="Document preview" className="min-w-0 rounded-2xl border bg-white p-5">
    <div className="flex items-start justify-between gap-2">
      <h2 className="break-all font-semibold">{passage?.filename || 'Preview'}</h2>
      <a href={url} download className="flex items-center gap-1 text-sm font-medium text-teal-800 hover:underline"><Download size={15}/>Download</a>
    </div>
    {error && <p role="alert" className="mt-3 text-sm text-rose-700">{error}</p>}
    {!passage && !error && <p className="mt-4 text-sm">Loading passage…</p>}
    {passage && <>
      <div className="my-4 flex flex-wrap items-center gap-2 text-sm text-slate-600">
        <button aria-label="Previous passage" disabled={!passage.chunk_index}
          onClick={()=>setSelector('index='+(passage.chunk_index-1))} className="rounded-lg border p-1.5 disabled:opacity-30"><ChevronLeft size={16}/></button>
        Passage {passage.chunk_index+1} of {passage.chunk_count}
        <button aria-label="Next passage" disabled={passage.chunk_index+1>=passage.chunk_count}
          onClick={()=>setSelector('index='+(passage.chunk_index+1))} className="rounded-lg border p-1.5 disabled:opacity-30"><ChevronRight size={16}/></button>
        <form key={passage.chunk_id} className="ml-auto flex items-center gap-2" onSubmit={e=>{
          e.preventDefault();
          setSelector('page='+new FormData(e.currentTarget).get('page'));
        }}>
          <label className="capitalize">{passage.location_type} <input className="w-16 rounded-md border p-1 text-center"
            type="number" required min="1" max={passage.total_pages} name="page" defaultValue={passage.location_value}/></label>
          of {passage.total_pages}
          <button className="rounded-md border px-2 py-1">Go</button>
        </form>
      </div>
      <article dir="auto" className="whitespace-pre-wrap break-words rounded-xl border-l-4 border-teal-600 bg-slate-50 p-5 text-[15px] leading-7">{highlight(passage.excerpt, query)}</article>
      {passage.filename.toLowerCase().endsWith('.pdf') && <>
        <button className="my-3 text-sm font-medium text-teal-800 hover:underline" onClick={()=>setPdf(!pdf)}>{pdf?'Hide PDF':'Open PDF at page '+passage.location_value}</button>
        {pdf && <PdfPage url={url} page={passage.location_value}/>}
      </>}
      <AskPassage key={passage.chunk_id} passage={passage}/>
    </>}
  </section>;
}
