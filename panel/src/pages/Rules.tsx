import { useLocation } from "react-router-dom";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  DndContext,
  closestCenter,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  DragEndEvent,
} from "@dnd-kit/core";
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { track, useTrackSearch } from "../analytics";
import { api, CanonicalRule } from "../api";
import { AskAbout } from "../components/AskAbout";
import { RuleBadges } from "../components/RuleBadges";
import { SourceCitation } from "../components/SourceCitation";
import { RuleEntryEditor } from "../components/RuleEditPanel";
import { EmptyState, Hero, PageHeader, PillTabs, Spinner } from "../components/ui";
import { ReviewByLanguage, ReviewSwitch, useReviewMode } from "../components/review/ReviewSwitch";
import { useReviewCounts } from "../context/ReviewCounts";
import { CatawbaGrammarReview } from "../components/review/CatawbaGrammarReview";
import { RulesReview } from "../components/review/RulesReview";
import { Taxonomy } from "../taxonomy";
import { useAuth } from "../context/AuthContext";
import { useDebouncedValue } from "../utils/useDebouncedValue";

const NOTE_CATEGORIES = [
  { id: "grammar" as const, label: "Grammar" },
  { id: "pronunciation" as const, label: "Pronunciation" },
  { id: "cultural" as const, label: "Cultural" },
];

interface RuleGroup {
  grammar_domain: string;
  label: string;
  count: number;
  rules: CanonicalRule[];
}

interface Stats {
  total: number;
  by_domain: Record<string, number>;
}

function SortableRuleCard({
  rule,
  taxonomy,
  editing,
  onEdit,
  readOnly,
}: {
  rule: CanonicalRule;
  taxonomy: Taxonomy;
  editing: boolean;
  onEdit: () => void;
  readOnly?: boolean;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id: rule.id,
  });
  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
  };

  return (
    <li
      ref={setNodeRef}
      style={style}
      className={`tile mb-3 p-5 ${isDragging ? "opacity-90 scale-[1.01] shadow-card-hover z-10" : ""}`}
    >
      <div className="flex gap-3">
        {!readOnly && (
          <button
            type="button"
            className="cursor-grab text-render-subtle hover:text-render-text px-1 shrink-0"
            {...attributes}
            {...listeners}
          >
            ⋮⋮
          </button>
        )}
        <div className="flex-1 min-w-0">
          <p className="text-base leading-relaxed text-render-text">{rule.content}</p>
          <RuleBadges
            taxonomy={taxonomy}
            grammar_domain={rule.grammar_domain}
            pos_tag={rule.pos_tag}
            construction_type={rule.construction_type}
            grammar_lineage={rule.grammar_lineage}
          />
          <div className="mt-2 flex flex-wrap items-baseline gap-x-3">
            <SourceCitation citation={rule.citation} />
            <AskAbout kind="rule" id={rule.id} title="This grammar rule" />
            {!readOnly && (
              <button type="button" onClick={onEdit} className="text-xs text-render-muted hover:text-white">
                {editing ? "Close" : "Edit"}
              </button>
            )}
          </div>
        </div>
      </div>
    </li>
  );
}

function GrammarRulesView({ taxonomy }: { taxonomy: Taxonomy }) {
  const { canWrite } = useAuth();
  const [groups, setGroups] = useState<RuleGroup[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeDomain, setActiveDomain] = useState<string | null>(null);
  const [posFilter, setPosFilter] = useState<string | null>(null);
  const [constructionFilter, setConstructionFilter] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search);
  const [editId, setEditId] = useState<string | null>(null);

  const requestSeq = useRef(0);

  const load = useCallback(() => {
    setLoading(true);
    const seq = ++requestSeq.current;
    const params = new URLSearchParams({ category: "grammar" });
    if (posFilter) params.set("pos_tag", posFilter);
    if (constructionFilter) params.set("construction_type", constructionFilter);
    if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());
    Promise.all([
      api<RuleGroup[]>(`/rules/grouped?${params}`),
      api<Stats>("/rules/stats?category=grammar"),
    ])
      .then(([g, s]) => {
        if (seq !== requestSeq.current) return;
        setGroups(g);
        setStats(s);
        setActiveDomain((prev) => prev ?? g[0]?.grammar_domain ?? null);
      })
      .finally(() => {
        if (seq === requestSeq.current) setLoading(false);
      });
  }, [posFilter, constructionFilter, debouncedSearch]);

  useEffect(() => {
    load();
  }, [load]);

  const resultCount = groups.reduce((sum, g) => sum + g.rules.length, 0);
  useTrackSearch("grammar_rules", debouncedSearch, !loading, resultCount);

  const visibleGroups = useMemo(() => {
    if (activeDomain) return groups.filter((g) => g.grammar_domain === activeDomain);
    return groups;
  }, [groups, activeDomain]);

  const activeGroup = visibleGroups[0];

  const sensors = useSensors(
    useSensor(PointerSensor),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates })
  );

  const onDragEnd = async (event: DragEndEvent) => {
    if (!canWrite || !activeGroup) return;
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    const rules = [...activeGroup.rules];
    const oldIndex = rules.findIndex((r) => r.id === active.id);
    const newIndex = rules.findIndex((r) => r.id === over.id);
    const reordered = arrayMove(rules, oldIndex, newIndex);
    setGroups((prev) =>
      prev.map((g) =>
        g.grammar_domain === activeGroup.grammar_domain ? { ...g, rules: reordered } : g
      )
    );
    await api("/rules/reorder", {
      method: "PATCH",
      body: JSON.stringify({
        category: "grammar",
        grammar_domain: activeGroup.grammar_domain,
        ordered_ids: reordered.map((r) => r.id),
      }),
    });
  };

  const domainNav = taxonomy.grammar_domains.map((d) => ({
    ...d,
    count: stats?.by_domain[d.id] ?? 0,
  }));

  return (
    <>
      <Hero
        title="Grammar rules"
        count={stats?.total}
        about="Sorted by grammar area, part of speech and construction. New rules start under To review."
      >
        <input
          type="search"
          placeholder="Search rules…"
          aria-label="Search rules"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="input-field mt-5 sm:max-w-md"
        />
      </Hero>
    <div className="gap-8 lg:flex">
      <label className="mb-4 block text-sm text-render-muted lg:hidden">
        Grammar area
        <select className="input-field mt-1.5" value={activeDomain ?? ""} onChange={(e) => setActiveDomain(e.target.value)}>
          {domainNav.map((d) => (
            <option key={d.id} value={d.id}>
              {d.label} ({d.count})
            </option>
          ))}
        </select>
      </label>
      <aside className="hidden w-52 shrink-0 space-y-1 lg:block">
        <p className="text-[10px] uppercase tracking-wider text-render-subtle px-3 mb-2">
          Grammar area
        </p>
        {domainNav.map((d) => (
          <button
            key={d.id}
            type="button"
            onClick={() => {
              track("change_view", "grammar_area", d.label);
              setActiveDomain(d.id);
            }}
            className={`w-full text-left rounded-full px-3 py-2 text-sm transition-all duration-200 flex justify-between gap-2 ${
              activeDomain === d.id
                ? "bg-white text-black"
                : "text-render-muted hover:bg-white/5 hover:text-render-text"
            }`}
          >
            <span className="truncate">{d.label}</span>
            <span className={`shrink-0 text-xs ${activeDomain === d.id ? "text-black/70" : "text-render-subtle"}`}>{d.count}</span>
          </button>
        ))}
      </aside>

      <div className="flex-1 min-w-0">
        <div className="mb-6 grid gap-3 sm:grid-cols-2">
          <label className="block min-w-0 text-sm text-render-muted">
            Part of speech
            <select className="input-field mt-1.5" value={posFilter ?? ""} onChange={(e) => {
                track("apply_filter", "part_of_speech", e.target.selectedOptions[0].text);
                setPosFilter(e.target.value || null);
              }}>
              <option value="">All</option>
              {taxonomy.pos_tags.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
          </label>
          <label className="block min-w-0 text-sm text-render-muted">
            Construction
            <select
              className="input-field mt-1.5"
              value={constructionFilter ?? ""}
              onChange={(e) => {
                track("apply_filter", "construction", e.target.selectedOptions[0].text);
                setConstructionFilter(e.target.value || null);
              }}
            >
              <option value="">All</option>
              {taxonomy.construction_types.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
          </label>
        </div>

        {loading ? (
          <div className="flex items-center gap-2 text-render-muted py-8">
            <Spinner />
            <span className="text-sm">Loading…</span>
          </div>
        ) : !activeGroup || activeGroup.rules.length === 0 ? (
          <EmptyState message="No rules match these filters." />
        ) : (
          <>
            <div className="mb-4">
              <h3 className="text-lg font-medium text-render-text">{activeGroup.label}</h3>
              <p className="text-xs text-render-muted mt-1">
                {taxonomy.grammar_domains.find((d) => d.id === activeGroup.grammar_domain)?.description}
              </p>
            </div>
            <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
              <SortableContext
                items={activeGroup.rules.map((r) => r.id)}
                strategy={verticalListSortingStrategy}
              >
                <ul>
                  {activeGroup.rules.map((r) => (
                    <div key={r.id}>
                      <SortableRuleCard
                        rule={r}
                        taxonomy={taxonomy}
                        editing={editId === r.id}
                        onEdit={() => setEditId(editId === r.id ? null : r.id)}
                        readOnly={!canWrite}
                      />
                      {canWrite && editId === r.id && (
                        <RuleEntryEditor
                          rule={r}
                          taxonomy={taxonomy}
                          onClose={() => setEditId(null)}
                          onSaved={load}
                        />
                      )}
                    </div>
                  ))}
                </ul>
              </SortableContext>
            </DndContext>
          </>
        )}
      </div>
    </div>
    </>
  );
}

function SimpleRulesList({ category, taxonomy }: { category: string; taxonomy: Taxonomy }) {
  const { canWrite } = useAuth();
  const [rules, setRules] = useState<CanonicalRule[]>([]);
  const [loading, setLoading] = useState(true);
  const [editId, setEditId] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    api<CanonicalRule[]>(`/rules?category=${category}`).then(setRules).finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [category]);

  if (loading) {
    return (
      <div className="flex items-center gap-2 text-render-muted py-8">
        <Spinner />
        <span className="text-sm">Loading…</span>
      </div>
    );
  }

  return (
    <>
      <Hero
        title={category === "pronunciation" ? "Pronunciation notes" : "Cultural notes"}
        count={rules.length}
        about="New notes start under To review."
      />
    <ul className="space-y-3">
      {rules.map((r) => (
        <li key={r.id} className="tile p-5">
          <p className="text-base leading-relaxed text-render-text">{r.content}</p>
          <div className="flex flex-wrap items-baseline gap-x-3">
            <SourceCitation citation={r.citation} />
            <AskAbout kind="rule" id={r.id} title={category === "pronunciation" ? "This pronunciation note" : "This cultural note"} />
          </div>
          {canWrite && (
            <button
              type="button"
              onClick={() => setEditId(editId === r.id ? null : r.id)}
              className="text-xs text-render-muted hover:text-white mt-2"
            >
              {editId === r.id ? "Close" : "Edit"}
            </button>
          )}
          {canWrite && editId === r.id && (
            <RuleEntryEditor
              rule={r}
              taxonomy={taxonomy}
              onClose={() => setEditId(null)}
              onSaved={load}
            />
          )}
        </li>
      ))}
    </ul>
    </>
  );
}

export default function Rules() {
  const { reviewing, setReviewing } = useReviewMode();
  const { counts } = useReviewCounts();
  const { key: visit, search: address } = useLocation();
  const [category, setCategory] = useState<(typeof NOTE_CATEGORIES)[number]["id"]>("grammar");
  const [taxonomy, setTaxonomy] = useState<Taxonomy | null>(null);

  useEffect(() => {
    if (!address) setCategory("grammar");
  }, [visit, address]);

  useEffect(() => {
    api<Taxonomy>("/rules/taxonomy").then(setTaxonomy);
  }, []);

  return (
    <div>
      <PageHeader
        title="Language rules"
        subtitle={
          reviewing
            ? "Rules taken from sources, waiting for you to approve or reject."
            : undefined
        }
      />

      <ReviewSwitch reviewing={reviewing} onChange={setReviewing} waiting={{ woccon: counts.rules, catawba: counts.catawba_grammar }} />

      {!reviewing && (
        <div className="mb-6">
          <PillTabs
            options={NOTE_CATEGORIES}
            value={category}
            onChange={(next) => {
              track("change_view", "rules_tab", next);
              setCategory(next);
            }}
          />
        </div>
      )}

      {reviewing ? (
        <ReviewByLanguage
          waiting={{ woccon: counts.rules, catawba: counts.catawba_grammar }}
          sections={{
            woccon: {
              title: "Woccon rules",
              about: "Approving a rule puts it straight into the grammar rules, and the chatbot starts using it.",
              tip: "Rules say how Woccon words sound and how they're put together. An approved rule is what we follow when we build a missing word, and what people learn from on this page.",
              children: <RulesReview taxonomy={taxonomy} />,
            },
            catawba: {
              title: "Catawba grammar",
              about: "Word parts, compounds and meanings from Catawba grammars. Evidence only: never Woccon rules or teaching material.",
              tip: "Knowing how Catawba builds its words helps us spot the same pieces inside Woccon ones. What you approve is used for comparing the two languages.",
              children: <CatawbaGrammarReview />,
            },
          }}
        />
      ) : category === "grammar" && taxonomy ? (
        <GrammarRulesView taxonomy={taxonomy} />
      ) : taxonomy ? (
        <SimpleRulesList category={category} taxonomy={taxonomy} />
      ) : null}
    </div>
  );
}
