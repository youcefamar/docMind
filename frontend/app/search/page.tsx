'use client';

import { useEffect, useState } from 'react';
import { FileText, Search } from 'lucide-react';
import DocumentPreview, { Passage, readJson } from '@/components/DocumentPreview';

type Doc = { id: string; filename: string; category: string; chunk_count: number };
type ResponseData = { results: Passage[]; elapsed_ms: number; mode: string };
const modes = {
  keyword: 'Match words, filenames and reference codes. No models required.',
  semantic: 'Find related meanings with local embeddings.',
  hybrid: 'Combine semantic matches with BM25 keyword ranking.',
};

export default function SearchPage() {
  const [docs, setDocs] = useState<Doc[]>([]);
  const [category, setCategory] = useState('All');
  const [mode, setMode] = useState<keyof typeof modes>('keyword');
  const [query, setQuery] = useState('');
  const [data, setData] = useState<ResponseData>();
  const [active, setActive] = useState<{id: string; index: number}>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    readJson<Doc[]>('docs', {signal: controller.signal}).then(list => {
      setDocs(list);
      const id = new URLSearchParams(window.location.search).get('document');
      if (id && list.some(d => d.id === id)) setActive({id, index: 0});
    }).catch(e => { if (!controller.signal.aborted) setError(e.message); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, []);

  function reset() {
    setData(undefined);
    setActive(undefined);
    setError('');
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    reset();
    if (!query.trim()) return;
    setLoading(true);
    try {
      const result = await readJson<ResponseData>('search', {
        method: 'POST', headers: {'Content-Type':'application/json'},
        body: JSON.stringify({query, mode, category, limit: 10}),
      });
      setData(result);
      const first = result.results[0];
      if (first) setActive({id:first.document_id, index:first.chunk_index});
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  const items = data ? data.results.map(p => ({
    id:p.document_id, index:p.chunk_index, name:p.filename, category:p.category,
    label:p.location_type + ' ' + p.location_value, text:p.excerpt,
  })) : docs.filter(d => category === 'All' || d.category === category).map(d => ({
    id:d.id, index:0, name:d.filename, category:d.category, label:d.chunk_count + (d.chunk_count === 1 ? ' passage' : ' passages'), text:'',
  }));

  return <div className="mx-auto max-w-[1500px] p-4 sm:p-7">
    <h1 className="text-2xl font-semibold tracking-tight">Document search</h1>
    <form onSubmit={submit} className="mt-5 rounded-2xl border bg-white p-4">
      <div className="flex items-center gap-3">
        <Search className="h-5 w-5 shrink-0 text-slate-500"/>
        <input aria-label="Search documents" type="search" value={query} maxLength={512}
          onChange={e => {setQuery(e.target.value); reset();}} disabled={loading}
          className="min-w-0 flex-1 py-2 outline-none focus:ring-2 focus:ring-slate-200"
          placeholder="Search passages or filenames"/>
        <button disabled={loading} className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">Search</button>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-3 border-t pt-3 text-sm">
        <div className="flex rounded-lg bg-slate-100 p-1">
          {(Object.keys(modes) as (keyof typeof modes)[]).map(m =>
            <button key={m} type="button" aria-pressed={mode===m} disabled={loading}
              onClick={() => {setMode(m); reset();}}
              className={'rounded-md px-3 py-1.5 capitalize ' + (m===mode ? 'bg-white font-medium shadow-sm' : 'text-slate-600')}>{m}</button>)}
        </div>
        <select aria-label="Category" value={category} disabled={loading}
          className="rounded-lg border bg-white px-3 py-2" onChange={e=>{setCategory(e.target.value);reset();}}>
          <option value="All">All categories</option>
          {Array.from(new Set(docs.map(d=>d.category))).sort().map(c=><option key={c}>{c}</option>)}
        </select>
        <p className="text-xs text-slate-500">{modes[mode]}</p>
      </div>
    </form>
    <div className="mt-5 grid items-start gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <section className="min-w-0 overflow-hidden rounded-2xl border bg-white">
        <div className="flex justify-between border-b px-4 py-3 text-sm font-semibold" aria-live="polite">
          {loading ? 'Loading…' : data ? items.length + (items.length === 1 ? ' passage returned' : ' passages returned') : 'Library · ' + items.length}
          {data && <span className="font-normal text-slate-500">{data.elapsed_ms} ms</span>}
        </div>
        {error && <p role="alert" className="p-4 text-sm text-rose-700">{error}</p>}
        {!loading && !error && !items.length && <p className="p-5 text-sm text-slate-500">{data ? 'No matches. Try fewer words or another category.' : 'No documents available in this category.'}</p>}
        <div className="max-h-[45vh] divide-y overflow-auto lg:max-h-[65vh]">
          {items.map(item=><button key={item.id+':'+item.index} onClick={()=>setActive({id:item.id,index:item.index})}
            aria-pressed={active?.id===item.id && active.index===item.index}
            className="block w-full p-4 text-left hover:bg-slate-50 aria-pressed:bg-teal-50 aria-pressed:shadow-[inset_3px_0_0_#0f766e]">
            <span className="flex items-center gap-2 text-sm font-medium"><FileText size={16} className="shrink-0 text-teal-700"/><span className="truncate">{item.name}</span></span>
            <span className="mt-1 block text-xs capitalize text-slate-500">{item.category} · {item.label}</span>
            {item.text && <span dir="auto" className="mt-2 line-clamp-3 text-sm leading-6 text-slate-700">{item.text}</span>}
          </button>)}
        </div>
      </section>
      {active ? <DocumentPreview key={active.id+':'+active.index} id={active.id} initialIndex={active.index} query={data ? query.trim() : ''}/> :
        <div className="rounded-2xl border border-dashed p-12 text-center text-sm text-slate-500">
          <FileText className="mx-auto mb-3 text-slate-400"/>Select a document or passage to preview it.
        </div>}
    </div>
  </div>;
}
