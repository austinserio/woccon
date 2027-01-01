import { useEffect, useRef, useState } from "react";
import { api, PendingCatawba, PendingCatawbaListResponse, PendingCatawbaStats } from "../../api";
import { useReviewCounts } from "../../context/ReviewCounts";
import { useDebouncedValue } from "../../utils/useDebouncedValue";
import { CatawbaReviewCard } from "../CatawbaReviewCard";
import { EmptyState, Pager, Spinner } from "../ui";

const PAGE_SIZE = 25;

/** Every waiting Catawba word, to find one and look at it closely. The piles are worked through on the other screens. */
export function CatawbaList() {
  const { refresh } = useReviewCounts();
  const [rows, setRows] = useState<PendingCatawba[]>([]);
  const [total, setTotal] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const [stats, setStats] = useState<PendingCatawbaStats | null>(null);
  const [source, setSource] = useState("");
  const [search, setSearch] = useState("");
  const q = useDebouncedValue(search).trim();
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const latest = useRef(0);

  const load = () => {
    // A slow, older answer must not replace a newer one.
    const mine = ++latest.current;
    setLoading(true);
    const params = new URLSearchParams({ status: "pending", page: String(page), page_size: String(PAGE_SIZE) });
    if (source) params.set("document_id", source);
    if (q) params.set("q", q);
    api<PendingCatawbaListResponse>(`/pending/catawba/dictionary?${params}`).then((r) => {
      if (mine !== latest.current) return;
      if (!r.items.length && r.total && page > 1) return setPage(Math.ceil(r.total / PAGE_SIZE));
      setRows(r.items);
      setTotal(r.total);
      setLoaded(true);
    }).finally(() => mine === latest.current && setLoading(false));
    api<PendingCatawbaStats>("/pending/catawba/stats").then(setStats);
  };

  useEffect(load, [source, q, page]);

  const setStatus = async (id: string, status: string) => {
    await api(`/pending/catawba/${id}`, { method: "PATCH", body: JSON.stringify({ status }) });
    load();
    refresh();
  };

  const waiting = (stats?.sources ?? []).filter((s) => s.pending_count > 0 || s.document_id === source);

  return (
    <>
      <div className="mb-4 grid gap-3 sm:grid-cols-2">
        <label className="block min-w-0 text-sm text-render-muted">
          Source
          <select
            className="input-field mt-1.5"
            value={source}
            onChange={(e) => {
              setSource(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Catawba sources</option>
            {waiting.map((s) => (
              <option key={s.document_id} value={s.document_id}>
                {s.title} ({s.pending_count.toLocaleString()} waiting)
              </option>
            ))}
          </select>
        </label>
        <label className="block min-w-0 text-sm text-render-muted">
          Find
          <input
            type="search"
            className="input-field mt-1.5"
            placeholder="Catawba or English"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
        </label>
      </div>

      {rows.length > 0 && (
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <p className="w-full text-sm text-render-muted sm:mr-auto sm:w-auto" aria-live="polite">
            {loading ? "Loading…" : <>{(page - 1) * PAGE_SIZE + 1}–{(page - 1) * PAGE_SIZE + rows.length} of {total.toLocaleString()}</>}
          </p>
        </div>
      )}

      {!loaded && <Spinner label="Loading…" />}
      <ul aria-busy={loading} className={`space-y-3 transition-opacity ${loading ? "pointer-events-none opacity-40" : ""}`}>
        {rows.map((r) => (
          <CatawbaReviewCard
            key={r.id}
            row={r}
            onStatus={setStatus}
            onChanged={(u) => setRows((old) => old.map((x) => (x.id === u.id ? u : x)))}
          />
        ))}
      </ul>
      {loaded && rows.length === 0 && (
        <EmptyState message={source || q ? "Nothing waiting matches." : "No Catawba words waiting."} />
      )}
      <Pager page={page} pageSize={PAGE_SIZE} total={total} onChange={setPage} />
    </>
  );
}
