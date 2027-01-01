import { useEffect, useState } from "react";
import { api, PendingLexicon } from "../../api";
import { useReviewCounts } from "../../context/ReviewCounts";
import { LexiconTaxonomy } from "../../lexiconTaxonomy";
import { BaseWordPicker } from "../BaseWordPicker";
import { LexiconDuplicateCompare } from "../DuplicateCompare";
import { LexiconBadges } from "../LexiconBadges";
import { PendingLexiconForm } from "../PendingLexiconForm";
import { PronunciationGuide } from "../PronunciationGuide";
import { SourceCitation } from "../SourceCitation";
import { EmptyState } from "../ui";

/** Woccon words from sources, waiting to be approved or rejected. */
export function LexiconReview({ taxonomy: lexTaxonomy }: { taxonomy: LexiconTaxonomy | null }) {
  const { refresh } = useReviewCounts();
  const [rows, setRows] = useState<PendingLexicon[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [problem, setProblem] = useState("");
  const [dupOnly, setDupOnly] = useState(false);
  const [unmatchedOnly, setUnmatchedOnly] = useState(false);
  const [linkLexiconId, setLinkLexiconId] = useState<string | null>(null);
  const [compareLexiconId, setCompareLexiconId] = useState<string | null>(null);
  const [editLexiconId, setEditLexiconId] = useState<string | null>(null);
  const [showAddLexicon, setShowAddLexicon] = useState(false);

  const load = () => {
    const params = new URLSearchParams({ status: "pending" });
    if (dupOnly) params.set("duplicate_only", "true");
    if (unmatchedOnly) params.set("unmatched_only", "true");
    api<PendingLexicon[]>(`/pending/lexicon?${params}`).then((r) => {
      setRows(r);
      setLoaded(true);
    });
  };

  useEffect(() => {
    load();
  }, [dupOnly, unmatchedOnly]);

  /** Does it, says so if it was refused, and shows what is still waiting either way. */
  const save = async (path: string, init: RequestInit) => {
    setProblem("");
    await api(`/pending/lexicon/${path}`, init).catch((e: Error) => setProblem(e.message));
    load();
    refresh();
  };

  const setStatus = async (id: string, status: string) => {
    await save(id, { method: "PATCH", body: JSON.stringify({ status }) });
    setEditLexiconId(null);
  };

  const bulk = async (status: string) => {
    if (status === "approved" && !confirm(`Approve all ${rows.length} words? They go straight into the dictionary, and the chatbot starts using them.`)) return;
    await save("bulk", { method: "POST", body: JSON.stringify({ ids: rows.map((r) => r.id), status }) });
  };

  const onLexiconSaved = () => {
    setShowAddLexicon(false);
    setEditLexiconId(null);
    load();
    refresh();
  };

  const linkToBase = async (pendingId: string, baseEntryId: string) => {
    await api(`/pending/lexicon/${pendingId}/link-base`, {
      method: "POST",
      body: JSON.stringify({ base_entry_id: baseEntryId }),
    });
    setLinkLexiconId(null);
    load();
    refresh();
  };

  const promoteToBase = async (pendingId: string) => {
    await save(`${pendingId}/promote-base`, { method: "POST" });
  };

  return (
    <>
      <div className="flex flex-wrap gap-x-6">
      <label className="flex items-center gap-3 mb-4 cursor-pointer group">
        <input
          type="checkbox"
          checked={dupOnly}
          onChange={(e) => {
            setDupOnly(e.target.checked);
            if (e.target.checked) setUnmatchedOnly(false);
          }}
          className="h-4 w-4 rounded border-render-border bg-render-surface accent-water-teal"
        />
        <span className="text-sm text-render-muted group-hover:text-render-text transition-colors">
          Show possible duplicates only
        </span>
      </label>
      <label className="flex items-center gap-3 mb-4 cursor-pointer group">
        <input
          type="checkbox"
          checked={unmatchedOnly}
          onChange={(e) => {
            setUnmatchedOnly(e.target.checked);
            if (e.target.checked) setDupOnly(false);
          }}
          className="h-4 w-4 rounded border-render-border bg-render-surface accent-water-teal"
        />
        <span className="text-sm text-render-muted group-hover:text-render-text transition-colors">
          Show unmatched to base vocabulary only
        </span>
      </label>
      </div>
      <div className="flex flex-wrap gap-2 mb-4">
        <button
          type="button"
          onClick={() => {
            setShowAddLexicon(true);
            setEditLexiconId(null);
          }}
          className="btn-secondary"
        >
          Add lexicon entry
        </button>
        <button type="button" disabled={!rows.length} onClick={() => bulk("approved")} className="btn-secondary">
          Approve all
        </button>
      </div>
      {showAddLexicon && lexTaxonomy && (
        <div className="mb-4">
          <PendingLexiconForm
            taxonomy={lexTaxonomy}
            onSaved={onLexiconSaved}
            onCancel={() => setShowAddLexicon(false)}
          />
        </div>
      )}
      {problem && <p role="alert" className="mb-4 text-sm text-red-300">{problem}</p>}
      <ul className="space-y-3">
        {rows.map((r) => (
          <li key={r.id} className="tile word-top border-t-woccon p-5 sm:p-6">
            {editLexiconId === r.id && lexTaxonomy ? (
              <PendingLexiconForm
                entry={r}
                taxonomy={lexTaxonomy}
                onSaved={onLexiconSaved}
                onCancel={() => setEditLexiconId(null)}
              />
            ) : (
              <>
                <p className="break-words text-2xl font-semibold leading-snug text-woccon">{r.woccon}</p>
                <p className="mt-0.5 text-base text-render-muted">
                  {r.english}
                  {r.pos && r.pos !== "unknown" && <span className="ml-2 text-sm text-render-subtle">{r.pos}</span>}
                </p>
                {r.pronunciation && (
                  <PronunciationGuide
                    pronunciation={r.pronunciation}
                    pronunciationAudioUrl={r.pronunciation_audio_url}
                  />
                )}
                {lexTaxonomy && (
                  <LexiconBadges
                    taxonomy={lexTaxonomy}
                    teaching_unit={r.teaching_unit}
                    word_class={r.word_class}
                    lesson_band={r.lesson_band}
                  />
                )}
                <SourceCitation citation={r.citation} />
                {r.status === "modified" && (
                  <span className="badge border border-water-sky/45 text-water-ice mt-2 inline-flex">
                    Modified
                  </span>
                )}
                {r.base_match && (
                  <span className="badge border border-water-teal/40 text-water-mint mt-2 inline-flex text-xs">
                    → matches {r.base_match.woccon} ({r.base_match.english})
                    {r.base_match_score != null
                      ? ` · ${(r.base_match_score * 100).toFixed(0)}%`
                      : ""}
                  </span>
                )}
                {r.match_status === "unmatched" && (
                  <span className="badge-warn mt-2 inline-flex">Unmatched to base vocab</span>
                )}
                {r.duplicate_of_id && (
                  <span className="badge-warn mt-2 inline-flex">
                    Possible duplicate
                    {r.duplicate_score != null
                      ? ` (${(r.duplicate_score * 100).toFixed(0)}%)`
                      : ""}
                  </span>
                )}
                {r.duplicate_of_id && (
                  <div className="mt-3">
                    <button
                      type="button"
                      onClick={() =>
                        setCompareLexiconId(compareLexiconId === r.id ? null : r.id)
                      }
                      className="btn-secondary"
                    >
                      {compareLexiconId === r.id ? "Hide comparison" : "Compare duplicate"}
                    </button>
                  </div>
                )}
                {compareLexiconId === r.id && (
                  <LexiconDuplicateCompare
                    entry={r}
                    duplicateMatch={r.duplicate_match}
                    duplicateScore={r.duplicate_score}
                    taxonomy={lexTaxonomy}
                    onClose={() => setCompareLexiconId(null)}
                  />
                )}
                {r.match_status === "unmatched" && (
                  <div className="flex flex-wrap gap-2 mt-3">
                    <button
                      type="button"
                      onClick={() => setLinkLexiconId(linkLexiconId === r.id ? null : r.id)}
                      className="btn-secondary"
                    >
                      Link to existing word
                    </button>
                    <button
                      type="button"
                      onClick={() => promoteToBase(r.id)}
                      className="btn-primary"
                    >
                      Add to vocabulary
                    </button>
                  </div>
                )}
                {linkLexiconId === r.id && (
                  <BaseWordPicker
                    onSelect={(entry) => linkToBase(r.id, entry.id)}
                    onCancel={() => setLinkLexiconId(null)}
                  />
                )}
                <div className="flex gap-2 mt-4">
                  <button
                    type="button"
                    onClick={() => {
                      setEditLexiconId(r.id);
                      setShowAddLexicon(false);
                    }}
                    className="btn-secondary"
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    onClick={() => setStatus(r.id, "approved")}
                    className="btn-success"
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => setStatus(r.id, "rejected")}
                    className="btn-danger"
                  >
                    Reject
                  </button>
                </div>
              </>
            )}
          </li>
        ))}
      </ul>
      {loaded && rows.length === 0 && <EmptyState message="No Woccon words waiting for review." />}
    </>
  );
}
