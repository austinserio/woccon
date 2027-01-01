import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import { track, useTrackSearch } from "../analytics";
import {
  api,
  LexiconEntry,
  LexiconListResponse,
  PendingCatawba,
  PendingCatawbaListResponse,
  PendingCatawbaStats,
} from "../api";
import { LexiconEntryEditor } from "../components/LexiconEditPanel";
import { LexiconEntryCard } from "../components/LexiconEntryCard";
import { SourceCitation } from "../components/SourceCitation";
import { SourceStrip } from "../components/SourceStrip";
import { EmptyState, Hero, PageHeader, Pager, PillTabs, Spinner } from "../components/ui";
import { Language, ReviewByLanguage, ReviewSwitch, useReviewMode } from "../components/review/ReviewSwitch";
import { useReviewCounts } from "../context/ReviewCounts";
import { CatawbaReview } from "../components/review/CatawbaReview";
import { LexiconReview } from "../components/review/LexiconReview";
import { LexiconTaxonomy } from "../lexiconTaxonomy";
import { useAuth } from "../context/AuthContext";
import { useDebouncedValue } from "../utils/useDebouncedValue";

type ViewMode = "base" | "all" | "units";
/** Saraw is a dialect of Catawba with a tab of its own; the Catawba tab holds the rest, read as Esaw. */
type DictLanguage = Language | "saraw";
type SarawKind = "saraw" | "saraw_marked" | "saraw_speaker";

interface LexiconGroup {
  teaching_unit: string;
  label: string;
  count: number;
  entries: LexiconEntry[];
}

interface LexiconStats {
  total: number;
  base_count?: number;
  variant_count?: number;
  unmatched_pending?: number;
  by_teaching_unit: Record<string, number>;
}

/** The printed word a Catawba entry was read from, opened on request to keep the list short. */
function PrintedSource({ entry }: { entry: PendingCatawba }) {
  const [open, setOpen] = useState(false);
  const toggle = () => {
    if (!open) track("view_printed_word", "catawba_word", `${entry.catawba} (${entry.english})`);
    setOpen(!open);
  };
  return (
    <>
      <button
        type="button"
        aria-expanded={open}
        onClick={toggle}
        className="btn-secondary mt-3"
      >
        {open ? "Hide the printed word" : "Show the printed word"}
      </button>
      {open && entry.source_image && <SourceStrip rowId={entry.id} location={entry.source_image} />}
    </>
  );
}

export default function Dictionary() {
  const { canWrite, user } = useAuth();
  const { reviewing, setReviewing } = useReviewMode();
  const { counts } = useReviewCounts();
  const [searchParams, setSearchParams] = useSearchParams();
  // The address is the only record of what is open, so the menu's plain link always lands on Woccon.
  const catawbaDocFilter = searchParams.get("doc") || "";
  const lang = searchParams.get("lang");
  const dictLanguage: DictLanguage = lang === "saraw" ? "saraw" : catawbaDocFilter || lang === "catawba" ? "catawba" : "woccon";
  const sarawKind = (searchParams.get("kind") as SarawKind) || "saraw";
  const viewMode = (searchParams.get("view") as ViewMode) || "base";
  const { key: visit, search: address } = useLocation();

  const [taxonomy, setTaxonomy] = useState<LexiconTaxonomy | null>(null);
  const [groups, setGroups] = useState<LexiconGroup[]>([]);
  const [baseItems, setBaseItems] = useState<LexiconEntry[]>([]);
  const [allItems, setAllItems] = useState<LexiconEntry[]>([]);
  const [stats, setStats] = useState<LexiconStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeUnit, setActiveUnit] = useState<string | null>(null);
  const [wordClassFilter, setWordClassFilter] = useState<string | null>(null);
  const [bandFilter, setBandFilter] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search);
  // Bumped per fetch so a slow, older response can never overwrite a newer one.
  const requestSeq = useRef(0);
  const [editId, setEditId] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [allPage, setAllPage] = useState(1);
  const [allTotal, setAllTotal] = useState(0);
  const [allSort, setAllSort] = useState<"woccon" | "english">("woccon");
  const pageSize = 100;

  const [catawbaItems, setCatawbaItems] = useState<PendingCatawba[]>([]);
  const [catawbaTotal, setCatawbaTotal] = useState(0);
  const [catawbaElsewhere, setCatawbaElsewhere] = useState(0);
  const [catawbaPage, setCatawbaPage] = useState(1);
  const [catawbaSort, setCatawbaSort] = useState<"catawba" | "english">("catawba");
  const [catawbaStats, setCatawbaStats] = useState<PendingCatawbaStats | null>(null);

  useEffect(() => {
    api<LexiconTaxonomy>("/lexicon/taxonomy").then(setTaxonomy);
  }, []);

  // Again whenever the number waiting changes, which is what approving and rejecting do.
  useEffect(() => {
    api<PendingCatawbaStats>("/pending/catawba/stats").then(setCatawbaStats);
  }, [reviewing, counts.catawba]);

  useEffect(() => {
    if (address) return;
    setSearch("");
    setWordClassFilter(null);
    setBandFilter(null);
  }, [visit, address]);

  const loadWoccon = useCallback((isStale: () => boolean) => {
    const params = new URLSearchParams();
    if (wordClassFilter) params.set("word_class", wordClassFilter);
    if (bandFilter) params.set("lesson_band", bandFilter);
    if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());

    const requests: Promise<unknown>[] = [api<LexiconStats>("/lexicon/stats")];

    if (viewMode === "base") {
      const baseParams = new URLSearchParams(params);
      baseParams.set("page_size", "500");
      baseParams.set("sort", "order");
      requests.push(api<LexiconListResponse>(`/lexicon/base?${baseParams}`));
    } else if (viewMode === "all") {
      const allParams = new URLSearchParams(params);
      allParams.set("page", String(allPage));
      allParams.set("page_size", String(pageSize));
      allParams.set("sort", allSort);
      allParams.set("dedupe", "true");
      requests.push(api<LexiconListResponse>(`/lexicon?${allParams}`));
    } else {
      params.set("dedupe", "true");
      requests.push(api<LexiconGroup[]>(`/lexicon/grouped?${params}`));
    }

    return Promise.allSettled(requests).then((results) => {
      if (isStale()) return;
      const statsResult = results[0];
      if (statsResult.status === "fulfilled") {
        setStats(statsResult.value as LexiconStats);
      }
      const dataResult = results[1];
      if (dataResult.status !== "fulfilled") return;
      if (viewMode === "base") {
        const resp = dataResult.value as LexiconListResponse;
        setBaseItems(resp.items);
      } else if (viewMode === "all") {
        const resp = dataResult.value as LexiconListResponse;
        setAllItems(resp.items);
        setAllTotal(resp.total);
      } else {
        const g = dataResult.value as LexiconGroup[];
        setGroups(g);
        setActiveUnit((prev) => prev ?? g[0]?.teaching_unit ?? null);
      }
    });
  }, [viewMode, wordClassFilter, bandFilter, debouncedSearch, allPage, allSort]);

  const loadCatawba = useCallback((isStale: () => boolean) => {
    const params = new URLSearchParams({
      status: "approved",
      page: String(catawbaPage),
      page_size: String(pageSize),
      sort: catawbaSort,
      dialect: dictLanguage === "saraw" ? sarawKind : "catawba",
    });
    if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());
    if (catawbaDocFilter) params.set("document_id", catawbaDocFilter);
    return api<PendingCatawbaListResponse>(`/pending/catawba/dictionary?${params}`).then((resp) => {
      if (isStale()) return;
      setCatawbaItems(resp.items);
      setCatawbaTotal(resp.total);
      setCatawbaElsewhere(resp.elsewhere);
    });
  }, [catawbaPage, catawbaSort, debouncedSearch, catawbaDocFilter, dictLanguage, sarawKind]);

  const load = useCallback(() => {
    setLoading(true);
    const seq = ++requestSeq.current;
    const isStale = () => seq !== requestSeq.current;
    const promise = dictLanguage === "woccon" ? loadWoccon(isStale) : loadCatawba(isStale);
    promise.finally(() => {
      if (!isStale()) setLoading(false);
    });
  }, [dictLanguage, loadCatawba, loadWoccon]);

  useEffect(() => {
    if (!reviewing) load();
  }, [load, reviewing]);

  const resultCount =
    dictLanguage !== "woccon"
      ? catawbaTotal
      : viewMode === "base"
        ? baseItems.length
        : viewMode === "all"
          ? allTotal
          : groups.reduce((sum, g) => sum + g.entries.length, 0);
  useTrackSearch(`dictionary_${dictLanguage}`, debouncedSearch, !loading, resultCount);

  const activeGroup = useMemo(() => {
    if (!activeUnit) return groups[0];
    return groups.find((g) => g.teaching_unit === activeUnit) ?? groups[0];
  }, [groups, activeUnit]);

  const unitNav = useMemo(() => {
    if (!taxonomy) return [];
    return taxonomy.teaching_units.map((u) => ({
      ...u,
      count: stats?.by_teaching_unit[u.id] ?? 0,
    }));
  }, [taxonomy, stats]);

  const setMode = (mode: ViewMode) => {
    track("change_view", "dictionary_view", mode);
    setSearchParams(mode === "base" ? {} : { view: mode }, { replace: true });
    setEditId(null);
    setExpandedId(null);
    if (mode === "all") setAllPage(1);
  };

  const setLanguage = (lang: DictLanguage) => {
    track("change_view", "dictionary_language", lang);
    setSearchParams(lang === "woccon" ? {} : { lang }, { replace: true });
    setEditId(null);
    setExpandedId(null);
    setAllPage(1);
    setCatawbaPage(1);
  };

  /** Change some of the Catawba filters in the address and keep the rest. */
  const setCatawbaFilters = (change: { lang?: string; doc?: string; kind?: string }) => {
    const next = { lang: dictLanguage as string, doc: catawbaDocFilter, kind: sarawKind === "saraw" ? "" : (sarawKind as string), ...change };
    setSearchParams(Object.fromEntries(Object.entries(next).filter(([, v]) => v)), { replace: true });
    setCatawbaPage(1);
  };

  const toggleEntry = (entry: LexiconEntry) => {
    const opening = expandedId !== entry.id;
    if (opening) track("open_entry", "woccon_word", `${entry.woccon} (${entry.english})`);
    setExpandedId(opening ? entry.id : null);
  };

  const renderEntries = (entries: LexiconEntry[], showExpand: boolean) => (
    <ul className={viewMode === "units" ? "space-y-3" : "word-grid"}>
      {entries.map((entry) => (
        <li key={entry.id} className={`flex flex-col ${editId === entry.id ? "col-span-full" : ""}`}>
          <LexiconEntryCard
            entry={entry}
            taxonomy={taxonomy}
            editing={editId === entry.id}
            onEdit={canWrite ? () => setEditId(editId === entry.id ? null : entry.id) : undefined}
            showExpand={showExpand || entry.is_base_entry === true}
            expanded={expandedId === entry.id}
            onToggleExpand={() => toggleEntry(entry)}
          />
          {canWrite && editId === entry.id && taxonomy && (
            <LexiconEntryEditor
              entry={entry}
              taxonomy={taxonomy}
              onClose={() => setEditId(null)}
              onSaved={load}
            />
          )}
        </li>
      ))}
    </ul>
  );

  const renderCatawbaEntries = () => (
    <ul className="word-grid">
      {catawbaItems.map((entry) => (
        <li key={entry.id} className="tile p-5 sm:p-6">
          <p className="break-words text-2xl font-semibold leading-snug text-catawba">{entry.catawba}</p>
          <p className="mt-0.5 text-[15px] text-render-text">
            {entry.english}
            {entry.pos && entry.pos !== "unknown" && <span className="ml-2 text-sm text-render-subtle">{entry.pos}</span>}
          </p>
          {entry.woccon_cited && (
            <p className="text-xs text-render-subtle mt-1">
              Woccon cited in source: {entry.woccon_cited}
            </p>
          )}
          {entry.dialect && (
            <p className="mt-2 text-sm text-render-muted">
              <span className="font-medium text-render-text">
                {entry.dialect === "saraw" ? "Saraw" : entry.dialect === "esaw" ? "Esaw" : "Likely Saraw"}
              </span>
              . {entry.dialect_why}
            </p>
          )}
          {entry.status === "signed_in" && (
            <p className="mt-2 text-sm text-render-muted">Typed from the card, not reviewed. Only people who are signed in see this.</p>
          )}
          <SourceCitation citation={entry.citation} />
          {entry.source_image && <PrintedSource entry={entry} />}
        </li>
      ))}
    </ul>
  );

  // Someone searching one dialect's tab is told when the word is filed in the other.
  const otherDialect = (debouncedSearch.trim() || catawbaDocFilter) && catawbaElsewhere > 0 && (
    <p className="mb-4 text-sm text-render-muted">
      <button
        type="button"
        className="underline underline-offset-4 hover:text-render-text"
        onClick={() => setCatawbaFilters({ lang: dictLanguage === "saraw" ? "catawba" : "saraw", kind: "" })}
      >
        {catawbaElsewhere.toLocaleString()} more in the {dictLanguage === "saraw" ? "Catawba" : "Saraw"} tab
      </button>
    </p>
  );

  if (!taxonomy) {
    return (
      <div className="flex items-center gap-2 text-render-muted py-8">
        <Spinner />
        <span className="text-sm">Loading taxonomy…</span>
      </div>
    );
  }

  const hero =
    dictLanguage === "woccon"
      ? {
          title: "Woccon words",
          count: stats?.base_count,
          about: stats
            ? `The base words we teach from, with ${(stats.variant_count ?? 0).toLocaleString()} more spellings and mentions linked to them.`
            : "The words we teach from.",
        }
      : dictLanguage === "saraw"
        ? {
            title: "Saraw words",
            count: catawbaStats ? catawbaStats.approved_saraw + catawbaStats.approved_saraw_speaker : undefined,
            about: "Words from Saraw, one of the two Catawba dialects. Evidence for working out Woccon, never part of its dictionary.",
          }
        : {
            title: "Catawba words",
            count: catawbaStats
              ? catawbaStats.total_shown - catawbaStats.approved_saraw - catawbaStats.approved_saraw_speaker
              : undefined,
            about:
              (user ? "Approved Catawba words, with Siebert's cards for people who are signed in. " : "Approved Catawba words. ") +
              "Read as Esaw unless marked Saraw. Evidence for working out Woccon, never part of its dictionary.",
          };

  return (
    <div>
      <PageHeader
        title="Dictionary"
        subtitle={reviewing ? "Words taken from sources, waiting for you to approve or reject." : undefined}
      />

      <ReviewSwitch reviewing={reviewing} onChange={setReviewing} waiting={{ woccon: counts.lexicon, catawba: counts.catawba }} />

      {reviewing ? (
        <ReviewByLanguage
          waiting={{ woccon: counts.lexicon, catawba: counts.catawba }}
          sections={{
            woccon: {
              title: "Woccon words",
              about: "Approving a word puts it straight into the Woccon dictionary, and the chatbot starts using it.",
              tip: "These words were taken from sources, so each one has to be checked by a person before anyone learns it. Once a word is in the dictionary, people can look it up and the chatbot can teach it.",
              children: <LexiconReview taxonomy={taxonomy} />,
            },
            catawba: {
              title: "Catawba words",
              about: "Evidence for working out Woccon. These never enter the Woccon dictionary.",
              tip: "Catawba is Woccon's closest relative, and far more of it was written down. Each word you check is evidence we can trust when we compare the two, which is how we find the pieces inside Woccon words.",
              reviewed: catawbaStats ? catawbaStats.total_approved + catawbaStats.total_rejected : undefined,
              children: <CatawbaReview />,
            },
          }}
        />
      ) : (
        <>
      <div className="mb-5">
        <PillTabs
          options={[
            { id: "woccon", label: "Woccon" },
            { id: "catawba", label: "Catawba" },
            { id: "saraw", label: "Saraw" },
          ]}
          value={dictLanguage}
          onChange={setLanguage}
        />
      </div>

      <Hero title={hero.title} count={hero.count} about={hero.about}>
      <input
        type="search"
        placeholder={
          dictLanguage === "woccon"
            ? "Search Woccon or English…"
            : `Search ${dictLanguage === "saraw" ? "Saraw" : "Catawba"}, English, or cited Woccon…`
        }
        value={search}
        onChange={(e) => {
          setSearch(e.target.value);
          setAllPage(1);
          setCatawbaPage(1);
        }}
        aria-label="Search the dictionary"
        className="input-field mt-5 sm:max-w-md"
      />
      </Hero>

      {dictLanguage === "woccon" && (
        <label className="mb-4 flex items-center gap-3 text-sm text-render-muted">
          Show
          <select
            value={viewMode}
            onChange={(e) => setMode(e.target.value as ViewMode)}
            className="input-field max-w-[16rem]"
          >
            <option value="base">Base vocabulary</option>
            <option value="all">All entries</option>
            <option value="units">By teaching unit</option>
          </select>
        </label>
      )}

      {dictLanguage === "saraw" && (
        <div className="mb-5">
          <PillTabs
            options={[
              { id: "saraw", label: "All" },
              { id: "saraw_marked", label: "Marked Saraw", count: catawbaStats?.approved_saraw },
              { id: "saraw_speaker", label: "Likely Saraw", count: catawbaStats?.approved_saraw_speaker },
            ]}
            value={sarawKind}
            onChange={(kind: SarawKind) => {
              track("change_view", "saraw_kind", kind);
              setCatawbaFilters({ kind: kind === "saraw" ? "" : kind });
            }}
          />
          <p className="mt-3 max-w-2xl text-sm text-render-muted">
            Marked Saraw: Siebert or Rudes gives the word as the Saraw form. Likely Saraw: told by Margaret or Sally Brown, who
            spoke mostly Saraw but used Esaw words too.
          </p>
        </div>
      )}

      {dictLanguage !== "woccon" && (
        <>
          <div className="mb-5 flex flex-col gap-4 sm:flex-row sm:items-end">
            <label className="block min-w-0 flex-1 text-sm text-render-muted">
              Source
              <select
                className="input-field mt-1.5"
                value={catawbaDocFilter}
                onChange={(e) => {
                  const doc = e.target.value;
                  track("apply_filter", "catawba_source", e.target.selectedOptions[0].text);
                  setCatawbaFilters({ doc });
                }}
              >
                <option value="">All Catawba sources</option>
                {(catawbaStats?.sources ?? []).filter((s) => s.shown_count > 0 || s.document_id === catawbaDocFilter).map((s) => (
                  <option key={s.document_id} value={s.document_id}>
                    {s.title} ({s.shown_count.toLocaleString()} words)
                  </option>
                ))}
              </select>
            </label>
            <div className="shrink-0">
              <p className="mb-1.5 text-sm text-render-muted">Sort by</p>
              <PillTabs
                options={[
                  { id: "catawba", label: dictLanguage === "saraw" ? "Saraw" : "Catawba" },
                  { id: "english", label: "English" },
                ]}
                value={catawbaSort}
                onChange={setCatawbaSort}
              />
            </div>
          </div>
        </>
      )}

      {dictLanguage === "woccon" && viewMode !== "base" && (
        <>
          <div className="mb-5 grid gap-3 sm:grid-cols-2">
            <label className="block min-w-0 text-sm text-render-muted">
              Word class
              <select className="input-field mt-1.5" value={wordClassFilter ?? ""} onChange={(e) => {
                track("apply_filter", "word_class", e.target.selectedOptions[0].text);
                setWordClassFilter(e.target.value || null);
              }}>
                <option value="">All</option>
                {taxonomy.word_classes.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="block min-w-0 text-sm text-render-muted">
              Lesson band
              <select className="input-field mt-1.5" value={bandFilter ?? ""} onChange={(e) => {
                track("apply_filter", "lesson_band", e.target.selectedOptions[0].text);
                setBandFilter(e.target.value || null);
              }}>
                <option value="">All</option>
                {taxonomy.lesson_bands.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </>
      )}

      {dictLanguage === "woccon" && viewMode === "all" && (
        <div className="flex flex-wrap gap-2 mb-4 items-center">
          <span className="text-xs text-render-subtle">Sort:</span>
          <button
            type="button"
            onClick={() => setAllSort("woccon")}
            className={`pill-tab ${allSort === "woccon" ? "pill-tab-active" : "pill-tab-inactive"}`}
          >
            Woccon
          </button>
          <button
            type="button"
            onClick={() => setAllSort("english")}
            className={`pill-tab ${allSort === "english" ? "pill-tab-active" : "pill-tab-inactive"}`}
          >
            English
          </button>
        </div>
      )}

      {loading ? (
        <div className="flex items-center gap-2 text-render-muted py-8">
          <Spinner />
          <span className="text-sm">Loading…</span>
        </div>
      ) : dictLanguage !== "woccon" ? (
        catawbaItems.length === 0 ? (
          <>
            {otherDialect}
            <EmptyState message={`No approved ${dictLanguage === "saraw" ? "Saraw" : "Catawba"} entries match these filters.`} />
          </>
        ) : (
          <>
            {otherDialect}
            <p className="text-xs text-render-subtle mb-4">
              Showing {(catawbaPage - 1) * pageSize + 1}–
              {Math.min(catawbaPage * pageSize, catawbaTotal)} of {catawbaTotal}
            </p>
            {renderCatawbaEntries()}
            <Pager page={catawbaPage} pageSize={pageSize} total={catawbaTotal} onChange={setCatawbaPage} />
          </>
        )
      ) : viewMode === "base" ? (
        baseItems.length === 0 ? (
          <EmptyState message="No base vocabulary imported yet. Sync from Library." />
        ) : (
          <>
            <p className="text-xs text-render-subtle mb-4">
              Open a word's citations to see everywhere it is written down.
            </p>
            {renderEntries(baseItems, true)}
          </>
        )
      ) : viewMode === "all" ? (
        allItems.length === 0 ? (
          <EmptyState message="No entries match these filters." />
        ) : (
          <>
            <p className="text-xs text-render-subtle mb-4">
              Showing {(allPage - 1) * pageSize + 1}–{Math.min(allPage * pageSize, allTotal)} of{" "}
              {allTotal}
            </p>
            {renderEntries(allItems, false)}
            <Pager page={allPage} pageSize={pageSize} total={allTotal} onChange={setAllPage} />
          </>
        )
      ) : !activeGroup || activeGroup.entries.length === 0 ? (
        <EmptyState message="No entries match these filters." />
      ) : (
        <div className="gap-6 lg:flex">
          <label className="mb-5 block text-sm text-render-muted lg:hidden">
            Teaching unit
            <select className="input-field mt-1.5" value={activeUnit ?? ""} onChange={(e) => setActiveUnit(e.target.value)}>
              {unitNav.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.label} ({u.count})
                </option>
              ))}
            </select>
          </label>
          <aside className="hidden w-56 shrink-0 space-y-1 lg:block">
            <p className="text-[10px] uppercase tracking-wider text-render-subtle px-3 mb-2">
              Teaching unit
            </p>
            {unitNav.map((u) => (
              <button
                key={u.id}
                type="button"
                onClick={() => {
                  track("change_view", "teaching_unit", u.label);
                  setActiveUnit(u.id);
                }}
                className={`w-full text-left rounded-full px-3 py-2 text-sm transition-all duration-200 flex justify-between gap-2 ${
                  activeUnit === u.id
                    ? "bg-white text-black"
                    : "text-render-muted hover:bg-water-abyss hover:text-render-text"
                }`}
              >
                <span className="truncate">{u.label}</span>
                <span className={`shrink-0 text-xs ${activeUnit === u.id ? "text-black/70" : "text-render-subtle"}`}>{u.count}</span>
              </button>
            ))}
          </aside>
          <div className="flex-1 min-w-0">
            <div className="mb-4">
              <h3 className="text-lg font-medium text-render-text">{activeGroup.label}</h3>
              <p className="text-xs text-render-muted mt-1">
                {taxonomy.teaching_units.find((u) => u.id === activeGroup.teaching_unit)?.description}
              </p>
              <p className="text-xs text-render-subtle mt-1">
                {activeGroup.count} {activeGroup.count === 1 ? "word" : "words"} in this unit
              </p>
            </div>
            {renderEntries(activeGroup.entries, false)}
          </div>
        </div>
      )}
        </>
      )}
    </div>
  );
}
