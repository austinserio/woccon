import { useState } from "react";
import { api, PendingCatawba } from "../api";
import { SourceCitation } from "./SourceCitation";
import { SourceStrip } from "./SourceStrip";
import { Printed } from "./review/Printed";

const VERIFICATION: Record<string, { label: string; cls: string }> = {
  verified: { label: "Matches page", cls: "bg-water-teal/15 text-water-mint border-water-teal/40" },
  variant_review: { label: "Pick the printed form", cls: "bg-water-deep/40 text-water-ice border-water-sky/45" },
  needs_review_close_match: { label: "Close match, check", cls: "bg-water-deep/40 text-water-ice border-water-sky/45" },
  needs_review_not_found: { label: "Not found on page", cls: "border-water-sky bg-water-sky text-water-ink" },
  not_a_catawba_word: { label: "Not a Catawba word", cls: "border-water-sky bg-water-sky text-water-ink" },
  reviewed: { label: "Reviewed", cls: "bg-water-blue/10 text-water-blue border-water-blue/35" },
};

/**
 * One Catawba entry for review: the printed page strip it was read from, the verified reading,
 * the previous OCR form, and controls to choose or type the form as printed.
 */
export function CatawbaReviewCard({
  row,
  onStatus,
  onChanged,
}: {
  row: PendingCatawba;
  onStatus: (id: string, status: string) => void;
  onChanged: (row: PendingCatawba) => void;
}) {
  const [draft, setDraft] = useState(row.catawba);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const v = row.verification_status ? VERIFICATION[row.verification_status] : null;
  const loc = row.source_image;
  const choices = [
    ...(loc?.variants ?? []).map((x) => x.form),
    ...(loc?.suggested ? [loc.suggested] : []),
  ].filter((f, i, a) => f && a.indexOf(f) === i);

  const saveForm = async (form: string) => {
    if (!form.trim() || form === row.catawba) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await api<PendingCatawba>(`/pending/catawba/${row.id}`, {
        method: "PATCH",
        body: JSON.stringify({ catawba: form.trim() }),
      });
      setDraft(updated.catawba);
      onChanged(updated);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <li className="tile word-top border-t-catawba p-5 sm:p-6">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="break-words text-2xl font-semibold leading-snug text-catawba"><Printed>{row.catawba}</Printed></p>
          <p className="mt-0.5 text-base text-render-text">
            {row.english}
            {row.pos && row.pos !== "unknown" && <span className="ml-2 text-sm text-render-subtle">{row.pos}</span>}
          </p>
        </div>
        {v && <span className={`badge shrink-0 border ${v.cls}`}>{v.label}</span>}
      </div>

      {(row.catawba_prev && row.catawba_prev !== row.catawba) && (
        <dl className="mt-2 grid grid-cols-[auto,1fr] gap-x-3 gap-y-0.5 text-xs">
          <dt className="text-render-subtle">Page reading</dt>
          <dd className="text-render-text font-medium"><Printed>{row.catawba}</Printed></dd>
          <dt className="text-render-subtle">Old OCR form</dt>
          <dd className="text-render-muted line-through decoration-water-sky/60">{row.catawba_prev}</dd>
        </dl>
      )}
      {row.reviewer_notes && <p className="text-xs text-water-ice mt-2">{row.reviewer_notes}</p>}
      {row.woccon_cited && (
        <p className="text-xs text-render-subtle mt-1">Woccon cited in source: {row.woccon_cited}</p>
      )}

      {loc ? (
        <SourceStrip rowId={row.id} location={loc} />
      ) : (
        <p className="text-xs text-render-subtle mt-3">No page image location recorded for this entry yet.</p>
      )}

      <div className="mt-3 space-y-2">
        {choices.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-render-subtle">Use the form printed here:</span>
            {choices.map((f) => (
              <button
                key={f}
                type="button"
                disabled={saving || f === row.catawba}
                onClick={() => saveForm(f)}
                className={`min-h-[40px] rounded-full border px-4 text-base transition-colors ${
                  f === row.catawba
                    ? "border-water-teal/40 text-water-mint bg-water-teal/15 cursor-default"
                    : "border-render-border text-render-text hover:border-water-sky/45 hover:text-white"
                }`}
              >
                {f}
              </button>
            ))}
          </div>
        )}
        <div className="flex flex-wrap items-center gap-2">
          <label className="text-xs text-render-subtle" htmlFor={`form-${row.id}`}>
            Form as printed
          </label>
          <input
            id={`form-${row.id}`}
            className="input-field text-sm flex-1 min-w-[180px]"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            spellCheck={false}
          />
          <button
            type="button"
            className="btn-secondary"
            disabled={saving || !draft.trim() || draft === row.catawba}
            onClick={() => saveForm(draft)}
          >
            {saving ? "Saving…" : "Save form"}
          </button>
        </div>
        {error && <p className="text-xs text-red-400">{error}</p>}
      </div>

      <SourceCitation citation={row.citation} />
      {row.status === "modified" && (
        <span className="badge border border-water-sky/45 text-water-ice mt-2 inline-flex">Modified</span>
      )}
      <div className="mt-5 flex gap-2 [&>button]:flex-1 sm:[&>button]:flex-none">
        <button type="button" onClick={() => onStatus(row.id, "approved")} className="btn-success">
          Approve
        </button>
        <button type="button" onClick={() => onStatus(row.id, "rejected")} className="btn-danger">
          Reject
        </button>
      </div>
    </li>
  );
}
