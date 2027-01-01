import { useCallback, useEffect, useRef, useState } from "react";
import { track, useTrackSearch } from "../analytics";
import {
  api,
  CognateSet,
  CognateSetListResponse,
  CorrespondenceRule,
  CorrespondenceRuleListResponse,
} from "../api";
import { AskAbout } from "../components/AskAbout";
import { EmptyState, Hero, PageHeader, PillTabs, Spinner } from "../components/ui";
import { ReviewSwitch, useReviewMode } from "../components/review/ReviewSwitch";
import { useReviewCounts } from "../context/ReviewCounts";
import { LinksReview } from "../components/review/LinksReview";
import { useDebouncedValue } from "../utils/useDebouncedValue";

const TIERS: Record<string, string> = {
  certain: "Certain",
  partial: "Part of the word",
  possible: "Possible",
  ps_only: "No Catawba match",
};

const STATUS: Record<string, string> = {
  established: "Well supported",
  tentative: "Some words",
  singleton: "One word",
};

type Tab = "cognates" | "rules";

function TierBadge({ tier }: { tier: string }) {
  const styles: Record<string, string> = {
    certain: "bg-water-teal/15 text-water-mint border-water-teal/40",
    partial: "bg-water-deep/40 text-water-ice border-water-sky/45",
    possible: "bg-water-sky/10 text-water-sky border-water-sky/30",
    ps_only: "bg-water-blue/10 text-water-blue border-water-blue/35",
  };
  return (
    <span className={`badge border text-xs ${styles[tier] ?? "bg-white/5 text-render-muted border-render-border"}`}>
      {TIERS[tier] ?? tier}
    </span>
  );
}

function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    established: "bg-water-teal/15 text-water-mint border-water-teal/40",
    tentative: "bg-water-deep/40 text-water-ice border-water-sky/45",
    singleton: "bg-white/5 text-render-muted border-render-border",
  };
  return (
    <span className={`badge border text-xs ${styles[status] ?? styles.singleton}`}>
      {STATUS[status] ?? status}
    </span>
  );
}

export default function Comparative() {
  const { reviewing, setReviewing } = useReviewMode();
  const { counts } = useReviewCounts();
  const [tab, setTab] = useState<Tab>("cognates");
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search);
  const requestSeq = useRef(0);
  const [loading, setLoading] = useState(true);
  const [cognates, setCognates] = useState<CognateSet[]>([]);
  const [cognateTotal, setCognateTotal] = useState(0);
  const [rules, setRules] = useState<CorrespondenceRule[]>([]);
  const [ruleTotal, setRuleTotal] = useState(0);
  const [tierFilter, setTierFilter] = useState<string>("");
  const [kindFilter, setKindFilter] = useState<string>("differs");

  const load = useCallback(() => {
    setLoading(true);
    const seq = ++requestSeq.current;
    const done = () => {
      if (seq === requestSeq.current) setLoading(false);
    };
    if (tab === "cognates") {
      const params = new URLSearchParams({ page_size: "100" });
      if (debouncedSearch.trim()) params.set("gloss", debouncedSearch.trim());
      if (tierFilter) params.set("evidence_tier", tierFilter);
      api<CognateSetListResponse>(`/cognate-sets?${params}`)
        .then((resp) => {
          if (seq !== requestSeq.current) return;
          setCognates(resp.items);
          setCognateTotal(resp.total);
        })
        .finally(done);
    } else {
      const params = new URLSearchParams({ page_size: "100" });
      if (kindFilter) params.set("rule_kind", kindFilter);
      api<CorrespondenceRuleListResponse>(`/correspondence-rules?${params}`)
        .then((resp) => {
          if (seq !== requestSeq.current) return;
          setRules(resp.items);
          setRuleTotal(resp.total);
        })
        .finally(done);
    }
  }, [tab, debouncedSearch, tierFilter, kindFilter]);

  useEffect(() => {
    if (!reviewing) load();
  }, [load, reviewing]);

  useTrackSearch("cognate_sets", debouncedSearch, !loading && tab === "cognates", cognateTotal);

  const changeTab = (next: Tab) => {
    track("change_view", "comparative_tab", next);
    setTab(next);
  };

  return (
    <div>
      <PageHeader
        title="Comparative data"
        subtitle={
          reviewing
            ? "Proposed links between Woccon and Catawba words, waiting for you to approve or reject."
            : undefined
        }
      />

      <ReviewSwitch reviewing={reviewing} onChange={setReviewing} waiting={counts.links} />

      {reviewing ? (
        <LinksReview />
      ) : (
        <>
      <div className="mb-5">
        <PillTabs
          options={[
            { id: "cognates", label: "Matched words" },
            { id: "rules", label: "Matched sounds" },
          ]}
          value={tab}
          onChange={changeTab}
        />
      </div>

      <Hero
        title={tab === "cognates" ? "Matched words" : "Matched sounds"}
        count={(tab === "cognates" ? cognateTotal : ruleTotal) || undefined}
        about={
          tab === "cognates"
            ? "Lawson's Woccon words beside their matches in Catawba, or in the older Siouan languages where Catawba has none, as Blair Rudes set them out in 2000. The starred forms are Rudes's own rebuilt Woccon; the spellings to learn are in the Dictionary."
            : "Which Woccon sound lines up with which Catawba sound, and the words that show it."
        }
      >
        {tab === "cognates" ? (
          <div className="flex flex-wrap mt-5 gap-3">
            <input
              type="search"
              placeholder="Search by English meaning…"
            aria-label="Search by English meaning"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="input-field text-sm sm:max-w-md"
            />
            <select
              aria-label="How certain"
            value={tierFilter}
              onChange={(e) => {
                track("apply_filter", "evidence_tier", e.target.selectedOptions[0].text);
                setTierFilter(e.target.value);
              }}
              className="input-field text-sm sm:max-w-[12rem]"
            >
              <option value="">Every match</option>
              {Object.entries(TIERS).map(([id, label]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
          </div>
        ) : (
          <div className="flex flex-wrap mt-5 gap-3">
            <select
              aria-label="Which sounds"
            value={kindFilter}
              onChange={(e) => {
                track("apply_filter", "rule_kind", e.target.selectedOptions[0].text);
                setKindFilter(e.target.value);
              }}
              className="input-field text-sm sm:max-w-[14rem]"
            >
              <option value="">Every sound</option>
              <option value="differs">Where they differ</option>
              <option value="same">The same in both</option>
            </select>
          </div>
        )}
      </Hero>

      {loading ? (
        <Spinner label="Loading comparative data…" />
      ) : tab === "cognates" ? (
        cognates.length === 0 ? (
          <EmptyState title="No word sets" message="Nothing matches that search." />
        ) : (
          <div className="word-grid">
            {cognates.map((row) => (
              <article key={row.id} className="tile p-5 sm:p-6">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-display text-xl font-medium text-render-text first-letter:uppercase">{row.gloss}</h3>
                    <TierBadge tier={row.evidence_tier} />
                    <span className="text-xs text-render-muted">
                      Rudes 2000, appendix {row.rudes_appendix}, no. {row.rudes_item}
                    </span>
                  </div>
                  <dl className="mt-4 grid grid-cols-[auto,1fr] items-baseline gap-x-4 gap-y-1.5">
                    <dt className="text-sm text-render-subtle">Lawson wrote</dt>
                    <dd className="min-w-0 break-words text-base">
                      {row.lawson_form || "—"}
                      {row.lawson_form_corrected && <span className="text-sm text-render-subtle"> (Rudes reads {row.lawson_form_corrected})</span>}
                    </dd>
                    <dt className="text-sm text-render-subtle">Woccon</dt>
                    <dd className="min-w-0 break-words text-xl font-semibold text-woccon">{row.woccon_reconstituted ? `*${row.woccon_reconstituted}` : "—"}</dd>
                    <dt className="text-sm text-render-subtle">Catawba</dt>
                    <dd className="min-w-0 break-words text-xl font-semibold text-catawba">
                      {row.catawba_form || "—"}
                      {row.catawba_dialect && <span className="text-sm font-normal text-render-subtle"> ({row.catawba_dialect})</span>}
                    </dd>
                    {row.proto_siouan && (
                      <>
                        <dt className="text-sm text-render-subtle">Proto-Siouan</dt>
                        <dd className="min-w-0 break-words text-xl font-semibold">*{row.proto_siouan}</dd>
                      </>
                    )}
                  </dl>
                {row.notes && <p className="mt-4 border-t border-render-border pt-3 text-sm leading-relaxed text-render-muted">{row.notes}</p>}
                <div className="-mb-2 -ml-4 mt-2">
                  <AskAbout kind="match" id={row.id} title={row.gloss} />
                </div>
              </article>
            ))}
          </div>
        )
      ) : rules.length === 0 ? (
        <EmptyState title="No sounds" message="Nothing to show here yet." />
      ) : (
        <div className="word-grid">
          {rules.map((rule) => (
            <article key={rule.id} className="tile p-5 sm:p-6">
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge status={rule.correspondence_status} />
                {rule.environment && <span className="text-xs text-render-muted">{rule.environment}</span>}
              </div>
              <dl className="mt-3 grid grid-cols-[auto,1fr] items-baseline gap-x-4 gap-y-1">
                <dt className="text-sm text-render-subtle">Woccon</dt>
                <dd className="text-2xl font-semibold text-woccon">{rule.lhs}</dd>
                <dt className="text-sm text-render-subtle">Catawba</dt>
                <dd className="text-2xl font-semibold text-catawba">{rule.rhs}</dd>
              </dl>
              {rule.provenance_text && (
                <p className="mt-2 text-[15px] leading-relaxed">{rule.provenance_text}</p>
              )}
              {rule.examples.length > 0 && (
                <ul className="mt-3 space-y-1 text-sm text-render-muted">
                  {rule.examples.map((line) => (
                    <li key={line} className="first-letter:uppercase">{line}</li>
                  ))}
                </ul>
              )}
              <p className="mt-3 text-xs text-render-subtle">{rule.source}</p>
              <div className="-mb-2 -ml-4 mt-2">
                <AskAbout kind="sound" id={rule.id} title={`Woccon ${rule.lhs}, Catawba ${rule.rhs}`} />
              </div>
            </article>
          ))}
        </div>
      )}
        </>
      )}
    </div>
  );
}
