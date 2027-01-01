import { useEffect, useState } from "react";
import {
  api,
  ComparativeLink,
  ComparativeLinkDecision,
  ComparativeLinkStats,
  ComparativeLinkType,
  SameWordCheck,
  SameWordConfidence,
} from "../../api";
import { useReviewCounts } from "../../context/ReviewCounts";
import { EmptyState, Hero, PillTabs } from "../ui";

const LINK_TYPE_LABELS: Record<ComparativeLinkType, string> = {
  new_cognate: "New cognate",
  seed_gap: "Seed gap",
  scholar_conflict: "Scholar conflict",
  crosscheck: "Crosscheck",
};

type LinkFilter = "all" | ComparativeLinkType | "open";

const SAME_WORD_STYLES: Record<
  SameWordConfidence,
  { panel: string; badge: string; label: string }
> = {
  high: {
    panel: "border-water-teal/40 bg-water-teal/15",
    badge: "border-water-teal/40 text-water-mint",
    label: "Likely same word",
  },
  medium: {
    panel: "border-water-sky/30 bg-water-deep/15",
    badge: "border-water-sky/45 text-water-ice",
    label: "Verify forms",
  },
  low: {
    panel: "border-water-sky/30 bg-water-deep/15",
    badge: "border-water-sky/45 text-water-ice",
    label: "Verify carefully",
  },
  risky: {
    panel: "border-water-sky bg-water-sky/10",
    badge: "border-water-sky bg-water-sky text-water-ink",
    label: "Gloss collision risk",
  },
};

function needsSameWordConfirm(check?: SameWordCheck | null): boolean {
  return check?.same_word_confidence === "risky" || check?.same_word_confidence === "low";
}

function SameWordReviewPanel({
  check,
  acknowledged,
  onAckChange,
  showAck,
}: {
  check: SameWordCheck;
  acknowledged: boolean;
  onAckChange: (value: boolean) => void;
  showAck: boolean;
}) {
  const style = SAME_WORD_STYLES[check.same_word_confidence];
  return (
    <div className={`mt-3 rounded-lg border p-3 ${style.panel}`}>
      <div className="flex flex-wrap items-center gap-2 mb-2">
        <span className="text-xs font-semibold text-white uppercase tracking-wide">Same word?</span>
        <span className={`badge ${style.badge}`}>{style.label}</span>
        <span className="text-xs text-render-muted">
          Form similarity: {(check.form_similarity * 100).toFixed(0)}%
          {check.comparison ? ` (${check.comparison.replace(/_/g, " ")})` : ""}
        </span>
      </div>
      <div className="flex flex-wrap gap-2 mb-2">
        {check.prefix_warning?.detected && (
          <span className="badge-warn text-[10px]">Prefix mismatch</span>
        )}
        {check.pos_warning?.detected && (
          <span className="badge border border-water-sky bg-water-sky text-water-ink text-[10px]">POS clash</span>
        )}
        {check.gloss_only_risk && (
          <span className="badge border border-water-sky bg-water-sky text-water-ink text-[10px]">
            Gloss-only collision
          </span>
        )}
        {check.same_word_confidence === "medium" && (
          <span className="badge-warn text-[10px]">Tentative match</span>
        )}
      </div>
      {check.source_gloss && (
        <p className="text-xs text-render-muted">
          Source gloss: <span className="text-render-text">{check.source_gloss}</span>
        </p>
      )}
      {check.source_excerpt && (
        <p className="text-xs text-render-subtle mt-1 italic line-clamp-2">{check.source_excerpt}</p>
      )}
      <p className="text-xs text-render-text mt-2">{check.review_prompt}</p>
      {showAck && needsSameWordConfirm(check) && (
        <label className="flex items-start gap-2 mt-3 cursor-pointer group">
          <input
            type="checkbox"
            checked={acknowledged}
            onChange={(e) => onAckChange(e.target.checked)}
            className="mt-0.5 h-4 w-4 rounded border-render-border bg-render-surface accent-water-teal"
          />
          <span className="text-xs text-render-muted group-hover:text-render-text transition-colors">
            I confirm these are the same word, not just the same English gloss
          </span>
        </label>
      )}
    </div>
  );
}

/** Proposed links between Woccon and Catawba words. */
export function LinksReview() {
  const { refresh } = useReviewCounts();
  const [comparativeLinks, setComparativeLinks] = useState<ComparativeLink[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [comparativeStats, setComparativeStats] = useState<ComparativeLinkStats | null>(null);
  const [linkFilter, setLinkFilter] = useState<LinkFilter>("open");
  const [linkNoteId, setLinkNoteId] = useState<string | null>(null);
  const [linkNotes, setLinkNotes] = useState<Record<string, string>>({});
  const [sameWordAck, setSameWordAck] = useState<Record<string, boolean>>({});

  const load = () => {
    const linkParams = new URLSearchParams();
    if (linkFilter === "open") {
      linkParams.set("status", "open");
    } else if (linkFilter !== "all") {
      linkParams.set("type", linkFilter);
    }
    const linkQuery = linkParams.toString();
    api<ComparativeLink[]>(`/pending/comparative-links${linkQuery ? `?${linkQuery}` : ""}`).then(
      (r) => {
        setComparativeLinks(r);
        setLoaded(true);
      }
    );
    api<ComparativeLinkStats>("/pending/comparative-links/stats").then(setComparativeStats);
  };

  useEffect(() => {
    load();
  }, [linkFilter]);

  const setLinkDecision = async (
    itemKey: string,
    decision: ComparativeLinkDecision,
    reviewerNote?: string,
    sameWordConfirmed?: boolean
  ) => {
    await api(`/pending/comparative-links/${encodeURIComponent(itemKey)}`, {
      method: "PATCH",
      body: JSON.stringify({
        decision,
        reviewer_note: reviewerNote || undefined,
        same_word_confirmed: sameWordConfirmed || undefined,
      }),
    });
    setLinkNoteId(null);
    setSameWordAck((prev) => {
      const next = { ...prev };
      delete next[itemKey];
      return next;
    });
    load();
    refresh();
  };

  return (
    <>
      <Hero
        title="Do the two forms look like the same word?"
        count={comparativeStats?.open}
        level={
          comparativeStats && comparativeStats.open + comparativeStats.resolved
            ? comparativeStats.resolved / (comparativeStats.open + comparativeStats.resolved)
            : 0
        }
        tip="A link says a Woccon word and a Catawba word grew from the same older word. Good links show which sounds changed in each language, and that is how we work back to the language they both came from."
        about="A shared English meaning is not enough. Approve and Alias save to the cognate list right away."
      >
      <details className="group mt-3 text-sm">
        <summary className="inline-flex min-h-[40px] items-center gap-2 text-render-muted hover:text-white">
          Counts and full instructions
          <span aria-hidden className="transition-transform group-open:rotate-90">›</span>
        </summary>
        {comparativeStats && (
          <p className="text-xs text-render-muted mt-2">
            {comparativeStats.open} open · {comparativeStats.resolved} resolved · seed pool{" "}
            {comparativeStats.seed_pool_size ?? "—"} rows ·{" "}
            {comparativeStats.by_type?.new_cognate?.total ?? 0} new cognates ·{" "}
            {comparativeStats.by_type?.seed_gap?.total ?? 0} seed gaps ·{" "}
            {comparativeStats.by_type?.scholar_conflict?.total ?? 0} scholar conflicts
            {(comparativeStats.by_type?.crosscheck?.total ?? 0) > 0 &&
              ` · ${comparativeStats.by_type.crosscheck.total} crosschecks`}
            {comparativeStats.same_word && (
              <>
                {" "}
                · same-word: {comparativeStats.same_word.high ?? 0} likely ·{" "}
                {comparativeStats.same_word.medium ?? 0} verify ·{" "}
                {(comparativeStats.same_word.low ?? 0) + (comparativeStats.same_word.risky ?? 0)}{" "}
                need careful review
              </>
            )}
          </p>
        )}
        {comparativeStats?.instructions && (
          <p className="text-xs text-render-subtle mt-2 leading-relaxed">{comparativeStats.instructions}</p>
        )}
      </details>
      </Hero>

      <div className="mb-5">
        <PillTabs
          options={[
            { id: "open", label: "Waiting" },
            { id: "all", label: "All" },
            { id: "new_cognate", label: "New cognates" },
            { id: "seed_gap", label: "Seed gaps" },
            { id: "scholar_conflict", label: "Scholar conflicts" },
          ]}
          value={linkFilter}
          onChange={setLinkFilter}
        />
      </div>

      <ul className="space-y-4">
        {comparativeLinks.map((item) => {
          const resolved = item.status === "resolved";
          const check = item.same_word_check;
          const ackRequired = needsSameWordConfirm(check);
          const acked = sameWordAck[item.item_key] ?? false;
          const approveBlocked = ackRequired && !acked;
          const wocconDisplay =
            item.woccon_reconstituted && item.lawson_form
              ? `${item.woccon_reconstituted} (Lawson: ${item.lawson_form})`
              : item.woccon;
          return (
            <li key={item.item_key} className="tile p-5 sm:p-6">
              <div className="flex flex-wrap items-center gap-2 mb-2">
                <span className="badge border border-water-blue/35 text-water-blue">
                  {LINK_TYPE_LABELS[item.item_type]}
                </span>
                {item.confidence && (
                  <span className="text-[10px] uppercase tracking-wider text-render-subtle">
                    {item.confidence}
                  </span>
                )}
                {item.recommended_action && (
                  <span className="badge border border-water-sky/30 text-water-sky text-[10px]">
                    suggest: {item.recommended_action}
                  </span>
                )}
                {resolved && item.decision && (
                  <span className="badge border border-water-teal/40 text-water-mint">
                    {item.decision}
                  </span>
                )}
              </div>
              <p className="mb-2 mt-3 font-display text-2xl font-medium">
                {item.gloss}
              </p>
              {wocconDisplay && (
                <p className="mt-1 text-sm text-render-muted">
                  Woccon: <span className="text-lg font-semibold text-woccon">{wocconDisplay}</span>
                  {item.woccon_pos && (
                    <span className="text-render-subtle"> · POS {item.woccon_pos}</span>
                  )}
                </p>
              )}
              {item.rudes_catawba && (
                <p className="mt-1 text-sm text-render-muted">
                  Rudes Catawba:{" "}
                  <span className="text-lg font-semibold text-catawba">{item.rudes_catawba}</span>
                </p>
              )}
              {item.staging_catawba && (
                <p className="mt-1 text-sm text-render-muted">
                  Staging candidate:{" "}
                  <span className="text-lg font-semibold text-catawba">{item.staging_catawba}</span>
                  {item.catawba_pos && (
                    <span className="text-render-subtle"> · POS {item.catawba_pos}</span>
                  )}
                  {item.source && (
                    <span className="text-render-subtle"> · {item.source}</span>
                  )}
                </p>
              )}
              <p className="text-xs text-render-subtle mt-2">
                Linker form similarity:{" "}
                {item.form_similarity != null
                  ? `${(item.form_similarity * 100).toFixed(0)}%`
                  : "—"}
                {item.match_kind && ` · ${item.match_kind}`}
                {item.action && ` · ${item.action.replace(/_/g, " ")}`}
              </p>
              {check && (
                <SameWordReviewPanel
                  check={check}
                  acknowledged={acked}
                  onAckChange={(value) =>
                    setSameWordAck((prev) => ({ ...prev, [item.item_key]: value }))
                  }
                  showAck={!resolved}
                />
              )}
              {item.reviewer_note && (
                <p className="text-xs text-render-muted mt-2 italic">{item.reviewer_note}</p>
              )}
              {!resolved && (
                <>
                  {linkNoteId === item.item_key && (
                    <textarea
                      className="input-field text-xs w-full mt-3 min-h-[60px]"
                      placeholder="Optional reviewer note"
                      value={linkNotes[item.item_key] ?? ""}
                      onChange={(e) =>
                        setLinkNotes((prev) => ({ ...prev, [item.item_key]: e.target.value }))
                      }
                    />
                  )}
                  <div className="flex flex-wrap gap-2 mt-4">
                    <button
                      type="button"
                      disabled={approveBlocked}
                      onClick={() =>
                        setLinkDecision(
                          item.item_key,
                          "approved",
                          linkNotes[item.item_key],
                          ackRequired ? acked : undefined
                        )
                      }
                      className="btn-success disabled:opacity-40 disabled:cursor-not-allowed"
                      title={
                        approveBlocked
                          ? "Confirm Same word? before approving"
                          : undefined
                      }
                    >
                      Approve (commits to seed)
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setLinkDecision(
                          item.item_key,
                          "rejected",
                          linkNotes[item.item_key]
                        )
                      }
                      className="btn-danger"
                    >
                      Reject
                    </button>
                    <button
                      type="button"
                      disabled={approveBlocked}
                      onClick={() =>
                        setLinkDecision(
                          item.item_key,
                          "alias",
                          linkNotes[item.item_key],
                          ackRequired ? acked : undefined
                        )
                      }
                      className="btn-secondary disabled:opacity-40 disabled:cursor-not-allowed"
                      title={
                        approveBlocked
                          ? "Confirm Same word? before aliasing"
                          : undefined
                      }
                    >
                      Alias
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setLinkDecision(item.item_key, "unsure", linkNotes[item.item_key])
                      }
                      className="btn-secondary"
                    >
                      Unsure
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setLinkNoteId(linkNoteId === item.item_key ? null : item.item_key)
                      }
                      className="btn-secondary"
                    >
                      {linkNoteId === item.item_key ? "Hide note" : "Add note"}
                    </button>
                  </div>
                </>
              )}
            </li>
          );
        })}
      </ul>
      {loaded && comparativeLinks.length === 0 && <EmptyState message="No links to show." />}
    </>
  );
}
