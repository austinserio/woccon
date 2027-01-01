import { useEffect, useState } from "react";
import { api, PendingRule } from "../../api";
import { useReviewCounts } from "../../context/ReviewCounts";
import { Taxonomy } from "../../taxonomy";
import { RuleDuplicateCompare } from "../DuplicateCompare";
import { PendingRuleForm } from "../PendingRuleForm";
import { RuleBadges } from "../RuleBadges";
import { SourceCitation } from "../SourceCitation";
import { EmptyState } from "../ui";

/** Woccon rules waiting to be approved or rejected. */
export function RulesReview({ taxonomy }: { taxonomy: Taxonomy | null }) {
  const { refresh } = useReviewCounts();
  const [rows, setRows] = useState<PendingRule[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [problem, setProblem] = useState("");
  const [dupOnly, setDupOnly] = useState(false);
  const [compareRuleId, setCompareRuleId] = useState<string | null>(null);
  const [editRuleId, setEditRuleId] = useState<string | null>(null);
  const [showAddRule, setShowAddRule] = useState(false);

  const load = () => {
    const params = new URLSearchParams({ status: "pending" });
    if (dupOnly) params.set("duplicate_only", "true");
    api<PendingRule[]>(`/pending/rules?${params}`).then((r) => {
      setRows(r);
      setLoaded(true);
    });
  };

  useEffect(() => {
    load();
  }, [dupOnly]);

  /** Does it, says so if it was refused, and shows what is still waiting either way. */
  const save = async (path: string, init: RequestInit) => {
    setProblem("");
    await api(`/pending/rules/${path}`, init).catch((e: Error) => setProblem(e.message));
    load();
    refresh();
  };

  const setStatus = async (id: string, status: string) => {
    await save(id, { method: "PATCH", body: JSON.stringify({ status }) });
    setEditRuleId(null);
  };

  const bulk = async (status: string) => {
    if (status === "approved" && !confirm(`Approve all ${rows.length} rules? They go straight into the rules, and the chatbot starts using them.`)) return;
    await save("bulk", { method: "POST", body: JSON.stringify({ ids: rows.map((r) => r.id), status }) });
  };

  const onRuleSaved = () => {
    setShowAddRule(false);
    setEditRuleId(null);
    load();
    refresh();
  };

  return (
    <>
      <label className="flex items-center gap-3 mb-4 cursor-pointer group">
        <input
          type="checkbox"
          checked={dupOnly}
          onChange={(e) => setDupOnly(e.target.checked)}
          className="h-4 w-4 rounded border-render-border bg-render-surface accent-water-teal"
        />
        <span className="text-sm text-render-muted group-hover:text-render-text transition-colors">
          Show possible duplicates only
        </span>
      </label>
      <div className="flex flex-wrap gap-2 mb-4">
        <button
          type="button"
          onClick={() => {
            setShowAddRule(true);
            setEditRuleId(null);
          }}
          className="btn-secondary"
        >
          Add rule
        </button>
        <button type="button" disabled={!rows.length} onClick={() => bulk("approved")} className="btn-secondary">
          Approve all
        </button>
        <button type="button" disabled={!rows.length} onClick={() => bulk("rejected")} className="btn-ghost">
          Reject all
        </button>
      </div>
      {showAddRule && taxonomy && (
        <div className="mb-4">
          <PendingRuleForm taxonomy={taxonomy} onSaved={onRuleSaved} onCancel={() => setShowAddRule(false)} />
        </div>
      )}
      {problem && <p role="alert" className="mb-4 text-sm text-red-300">{problem}</p>}
      <ul className="space-y-4">
        {rows.map((r) => (
          <li key={r.id} className="tile word-top border-t-woccon p-5 sm:p-6">
            {editRuleId === r.id && taxonomy ? (
              <PendingRuleForm
                entry={r}
                taxonomy={taxonomy}
                onSaved={onRuleSaved}
                onCancel={() => setEditRuleId(null)}
              />
            ) : (
              <>
                <div className="flex flex-wrap items-center gap-2 mb-2">
                  <span className="text-[10px] uppercase tracking-wider text-render-subtle font-medium">
                    {r.category}
                  </span>
                  {r.status === "modified" && (
                    <span className="badge border border-water-sky/45 text-water-ice">Modified</span>
                  )}
                  {r.duplicate_of_id && (
                    <span className="badge-warn">
                      Duplicate {(r.duplicate_score ?? 0).toFixed(2)}
                    </span>
                  )}
                </div>
                <p className="text-base text-render-text leading-relaxed">{r.content}</p>
                <SourceCitation citation={r.citation} />
                {taxonomy && (
                  <RuleBadges
                    taxonomy={taxonomy}
                    grammar_domain={r.grammar_domain}
                    pos_tag={r.pos_tag}
                    construction_type={r.construction_type}
                    grammar_lineage={r.grammar_lineage}
                  />
                )}
                {r.duplicate_of_id && (
                  <div className="mt-3">
                    <button
                      type="button"
                      onClick={() =>
                        setCompareRuleId(compareRuleId === r.id ? null : r.id)
                      }
                      className="btn-secondary"
                    >
                      {compareRuleId === r.id ? "Hide comparison" : "Compare duplicate"}
                    </button>
                  </div>
                )}
                {compareRuleId === r.id && (
                  <RuleDuplicateCompare
                    entry={r}
                    duplicateMatch={r.duplicate_match}
                    duplicateScore={r.duplicate_score}
                    taxonomy={taxonomy}
                    onClose={() => setCompareRuleId(null)}
                  />
                )}
                <div className="flex gap-2 mt-4">
                  <button
                    type="button"
                    onClick={() => {
                      setEditRuleId(r.id);
                      setShowAddRule(false);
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
      {loaded && rows.length === 0 && <EmptyState message="No rules waiting for review." />}
    </>
  );
}
