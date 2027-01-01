import { useEffect, useState } from "react";
import { api, CatawbaGrammarDraft, CatawbaGrammarStats } from "../../api";
import { useReviewCounts } from "../../context/ReviewCounts";

/** Catawba word parts, compounds and meanings from grammar notes. They feed the comparison only. */
export function CatawbaGrammarReview() {
  const { refresh } = useReviewCounts();
  const [grammarDrafts, setGrammarDrafts] = useState<CatawbaGrammarDraft[]>([]);
  const [grammarStats, setGrammarStats] = useState<CatawbaGrammarStats | null>(null);

  const load = () => {
    api<CatawbaGrammarDraft[]>("/pending/catawba-grammar?status=pending").then(setGrammarDrafts);
    api<CatawbaGrammarStats>("/pending/catawba-grammar/stats").then(setGrammarStats);
  };
  const reload = () => {
    load();
    refresh();
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <>
      {grammarStats && (
        <p className="mb-4 text-sm text-render-muted">
          Approved so far: {grammarStats.approved_morphemes} word parts, {grammarStats.approved_compounds} compounds,{" "}
          {grammarStats.approved_senses} meanings
        </p>
      )}
      <ul className="space-y-4">
        {grammarDrafts.map((draft) => (
          <li key={draft.id} className="tile word-top border-t-catawba p-5 sm:p-6">
            <div className="flex flex-wrap items-center gap-2 mb-2">
              <span className="badge border border-water-blue/35 text-water-blue">
                {draft.draft_type}
              </span>
              <span className="text-[10px] uppercase tracking-wider text-render-subtle">
                {draft.confidence}
              </span>
            </div>
            {draft.source_path && (
              <p className="text-xs text-render-subtle">{draft.source_path}</p>
            )}
            {draft.source_excerpt && (
              <p className="text-xs text-render-muted mt-2 italic">{draft.source_excerpt}</p>
            )}
            <pre className="text-xs text-render-text mt-2 whitespace-pre-wrap break-words bg-render-surface/50 p-2 rounded">
              {JSON.stringify(draft.payload, null, 2)}
            </pre>
            <div className="flex flex-wrap gap-2 mt-4">
              <button
                type="button"
                onClick={() =>
                  api(`/pending/catawba-grammar/${draft.id}`, {
                    method: "PATCH",
                    body: JSON.stringify({ decision: "approved" }),
                  }).then(reload)
                }
                className="btn-success"
              >
                Approve
              </button>
              <button
                type="button"
                onClick={() =>
                  api(`/pending/catawba-grammar/${draft.id}`, {
                    method: "PATCH",
                    body: JSON.stringify({ decision: "rejected" }),
                  }).then(reload)
                }
                className="btn-danger"
              >
                Reject
              </button>
            </div>
          </li>
        ))}
        {grammarDrafts.length === 0 && (
          <li className="text-sm text-render-muted tile word-top border-t-catawba p-5 sm:p-6">
            No Catawba grammar notes waiting.
          </li>
        )}
      </ul>
    </>
  );
}
