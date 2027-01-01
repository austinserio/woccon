import { useState } from "react";
import { api } from "../../api";
import { useAuth } from "../../context/AuthContext";
import { Answer, DECIDED, decidedLabel, Decision, DecisionValue, Item, Verdict, verdictLabel, verdictsFor } from "./types";

const TONE: Record<Verdict, { off: string; on: string; text: string }> = {
  agree: { off: "border-water-teal text-water-mint", on: "border-water-teal bg-water-teal text-water-ink", text: "text-water-mint" },
  disagree: { off: "border-water-blue/70 text-water-blue", on: "border-water-blue bg-water-blue text-water-ink", text: "text-water-blue" },
  unsure: { off: "border-water-sky/70 text-water-sky", on: "border-water-sky bg-water-sky text-water-ink", text: "text-water-sky" },
  idea: { off: "border-water-teal text-water-mint", on: "border-water-teal bg-water-teal text-water-ink", text: "text-water-mint" },
  none: { off: "border-water-sky/70 text-water-sky", on: "border-water-sky bg-water-sky text-water-ink", text: "text-water-sky" },
};

export function VerdictMark({ item, verdict }: { item: Item; verdict: Verdict }) {
  return <span className={`whitespace-nowrap text-sm font-medium ${TONE[verdict].text}`}>You: {verdictLabel(item, verdict)}</span>;
}

function SaidBy({ item, a }: { item: Item; a: Answer }) {
  return (
    <li className="rounded-xl bg-white/[0.05] px-4 py-3">
      <p>
        <strong className="font-semibold">{a.mine ? "You" : a.who}</strong>{" "}
        <span className={`font-medium ${TONE[a.verdict].text}`}>{verdictLabel(item, a.verdict)}</span>
        {a.first_verdict !== a.verdict && (
          <span className="text-render-muted"> (first answered {verdictLabel(item, a.first_verdict).toLowerCase()})</span>
        )}
      </p>
      {a.reason && <p className="mt-1 whitespace-pre-wrap break-words">{a.reason}</p>}
      {a.reading && (
        <p className="mt-1 break-words">
          {item.kind === "relative" ? "Better match" : "Own reading"}: {a.reading}
        </p>
      )}
      {a.source && <p className="mt-1 break-words text-sm text-render-muted">Source: {a.source}</p>}
      {a.item_changed && <p className="mt-1 text-water-ice">This entry has been edited since that answer.</p>}
    </li>
  );
}

/** One person's answer, then everyone's. On a phone the choices stay at the bottom of the screen until one is picked.
 * Community members are asked nothing. */
export function AnswerBox({
  item,
  answers,
  question,
  sticky = false,
  optional = false,
  onSaved,
}: {
  item: Item;
  answers: Answer[];
  question: string;
  sticky?: boolean;
  optional?: boolean;
  onSaved: (itemId: string, answers: Answer[], decisions: Decision[]) => void;
}) {
  const { canAnswer } = useAuth();
  const mine = answers.find((a) => a.mine);
  const [editing, setEditing] = useState(false);
  const [verdict, setVerdict] = useState<Verdict | null>(null);
  const [reason, setReason] = useState("");
  const [reading, setReading] = useState("");
  const [source, setSource] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const choices = verdictsFor(item);
  const relative = item.kind === "relative";
  const open = canAnswer && (!mine || editing);

  const save = async () => {
    setSaving(true);
    setError("");
    try {
      const r = await api<{ answers: Answer[]; decisions: Decision[] }>("/word-review/answer", {
        method: "PUT",
        body: JSON.stringify({ item_id: item.id, verdict, reason, reading, source }),
      });
      setEditing(false);
      onSaved(item.id, r.answers, r.decisions);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Your answer was not saved. Please try again.");
    } finally {
      setSaving(false);
    }
  };

  const pinned = sticky && open && !verdict;
  return (
    <>
      {open && (
        <div
          className={`mt-7 rounded-2xl border border-white/[0.12] p-4 sm:p-5 ${
            pinned
              ? "sticky bottom-3 z-10 bg-[#071a2c]/95 shadow-[0_-8px_30px_rgba(0,0,0,0.5)] backdrop-blur sm:bottom-5"
              : "bg-white/[0.03]"
          }`}
        >
          <p className="mb-3 flex flex-wrap items-baseline gap-x-3 font-display text-base font-medium sm:text-lg">
            {question}
            {optional && <span className="font-sans text-sm font-normal text-render-muted">Optional</span>}
          </p>
          <div className={`grid gap-2 sm:flex ${relative ? "" : "auto-cols-fr grid-flow-col"}`} role="group" aria-label={`Your answer on ${relative ? "the relative of " : ""}${item.title}`}>
            {choices.map((v) => (
              <button
                key={v}
                type="button"
                aria-pressed={verdict === v}
                onClick={() => setVerdict(v)}
                className={`min-h-[46px] rounded-full border px-3 font-display text-[15px] font-medium transition-colors sm:min-w-[8rem] sm:px-6 ${
                  verdict === v ? TONE[v].on : `${TONE[v].off} hover:bg-white/[0.06]`
                }`}
              >
                {verdictLabel(item, v)}
              </button>
            ))}
          </div>
          {verdict && (
            <div className="mt-4 space-y-4">
              <label className="block text-sm text-render-muted">
                {verdict !== "idea" ? "Why? (optional)" : relative ? "Why you think it's related" : "Your idea"}
                <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={3} maxLength={5000} className="input-field mt-1.5" />
              </label>
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block text-sm text-render-muted">
                  {!relative ? "Your own reading (optional)" : verdict === "idea" ? "The related word, and its language" : "A better match, if you know one (optional)"}
                  <input value={reading} onChange={(e) => setReading(e.target.value)} maxLength={1000} className="input-field mt-1.5" />
                </label>
                <label className="block text-sm text-render-muted">
                  Source and page (optional)
                  <input value={source} onChange={(e) => setSource(e.target.value)} maxLength={1000} className="input-field mt-1.5" />
                </label>
              </div>
              <div className="flex gap-2">
                <button type="button" className="btn-primary" disabled={saving} onClick={save}>
                  {saving ? "Saving…" : "Save answer"}
                </button>
                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => {
                    setVerdict(null);
                    setEditing(false);
                  }}
                >
                  Cancel
                </button>
              </div>
            </div>
          )}
          {error && (
            <p role="alert" className="mt-3 text-sm text-red-300">
              {error}
            </p>
          )}
        </div>
      )}

      {answers.length > 0 && (
        <section className="mt-7">
          <h3 className="eyebrow mb-3">{optional ? "Answers on the relative" : "Answers"}</h3>
          <ul className="space-y-2 text-[15px]">
            {answers.map((a, i) => (
              <SaidBy key={i} item={item} a={a} />
            ))}
          </ul>
        </section>
      )}
      {canAnswer && mine && !editing && (
        <button
          type="button"
          className="btn-text mt-2"
          onClick={() => {
            setVerdict(mine.verdict);
            setReason(mine.reason);
            setReading(mine.reading);
            setSource(mine.source);
            setEditing(true);
          }}
        >
          Change my answer
        </button>
      )}
    </>
  );
}

type Choice = { value: DecisionValue; label: string; className: string };

const DECIDE: Record<"suggest" | "part" | "relative", { title: string; about: string; note: string; choices: Choice[]; stale: string }> = {
  suggest: {
    title: "Your decision as admin",
    about: "Approving records it and doesn't add the word to the dictionary.",
    note: "Note (optional)",
    choices: [
      { value: "approved", label: "Approve word", className: "btn-success" },
      { value: "rejected", label: "Reject word", className: "btn-danger" },
    ],
    stale: "The word or its evidence has changed since then, so it needs a new decision.",
  },
  part: {
    title: "Settle this piece",
    about: "A suggested word comes back once every piece in it is settled as agreed.",
    note: "Reason (needed)",
    choices: [
      { value: "agreed", label: "Agreed", className: "btn-success" },
      { value: "not_agreed", label: "Not agreed", className: "btn-danger" },
      { value: "needs_more", label: "Needs more evidence", className: "btn-secondary" },
    ],
    stale: "The piece or its evidence has changed since then, so it needs settling again.",
  },
  relative: {
    title: "Settle this relative",
    about: "Related or not, it leaves everyone's list and your decision shows. If it needs more evidence, it stays. The piece isn't affected.",
    note: "Reason (needed)",
    choices: [
      { value: "agreed", label: "Related", className: "btn-success" },
      { value: "not_agreed", label: "Not related", className: "btn-danger" },
      { value: "needs_more", label: "Needs more evidence", className: "btn-secondary" },
    ],
    stale: "The match or its evidence has changed since then, so it needs settling again.",
  },
};

/** An admin's decision: approve or reject a suggested word, or settle a piece or its relative with a reason. */
export function DecisionBox({
  item,
  answers,
  decision,
  readOnly = false,
  onDecided,
}: {
  item: Item;
  answers: Answer[];
  decision?: Decision;
  readOnly?: boolean;
  onDecided: (d: Decision[]) => void;
}) {
  const isAdmin = useAuth().isAdmin && !readOnly;
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const kind = item.kind === "part" || item.kind === "relative" ? item.kind : "suggest";
  const settling = kind !== "suggest";
  const text = DECIDE[kind];
  const decide = async (value: DecisionValue | "undecided") => {
    setSaving(true);
    setError("");
    try {
      const r = await api<{ decisions: Decision[] }>("/word-review/decision", {
        method: "PUT",
        body: JSON.stringify({ item_id: item.id, decision: value, version: item.version, note }),
      });
      setNote("");
      onDecided(r.decisions);
    } catch (e) {
      setError(e instanceof Error ? e.message : "The decision was not saved. Please try again.");
    } finally {
      setSaving(false);
    }
  };
  if (!isAdmin && !decision) return null;
  const stale = decision?.item_changed;
  const said = verdictsFor(item).map((v) => `${answers.filter((a) => a.verdict === v).length} “${verdictLabel(item, v)}”`);
  const later = decision ? answers.filter((a) => Date.parse(a.updated_at) > Date.parse(decision.decided_at)).length : 0;
  return (
    <section className="mt-7 rounded-2xl border border-white/[0.12] p-4 text-[15px] sm:p-5">
      <h3 className="font-display text-base font-medium sm:text-lg">{isAdmin ? text.title : kind === "relative" ? "Decision on the relative" : "Decision"}</h3>
      {decision && (
        <div className="mt-2">
          <p>
            <strong className={DECIDED[decision.decision].tone}>
              {decision.decision === "approved" ? "Approved as a regenerated word" : decidedLabel(item, decision.decision)}
            </strong>{" "}
            by {decision.who}.{decision.decision === "approved" && " Not recorded by Lawson, and not in the dictionary."}
          </p>
          {decision.note && <p className="mt-1 whitespace-pre-wrap break-words">{decision.note}</p>}
          {stale && <p className="mt-1 text-water-ice">{text.stale}</p>}
          {isAdmin && settling && later > 0 && (
            <p className="mt-1 text-water-ice">{later === 1 ? "1 answer has" : `${later} answers have`} come in since.</p>
          )}
        </div>
      )}
      {isAdmin && (!decision || stale) && (
        <>
          {settling && <p className="mt-1">{answers.length ? `Answers so far: ${said.join(", ")}.` : "Nobody has answered yet."}</p>}
          <p className="mt-1 text-sm text-render-muted">{text.about}</p>
          <label className="mt-4 block text-sm text-render-muted">
            {text.note}
            <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={5000} required={settling} className="input-field mt-1.5" />
          </label>
          <div className="mt-4 flex flex-wrap gap-2">
            {text.choices.map((c) => (
              <button
                key={c.value}
                type="button"
                className={c.className}
                disabled={saving || (settling && !note.trim())}
                onClick={() => decide(c.value)}
              >
                {kind === "relative" && c.value !== "needs_more" ? decidedLabel(item, c.value) : c.label}
              </button>
            ))}
          </div>
        </>
      )}
      {isAdmin && decision && !stale && (
        <button type="button" className="btn-text mt-2" disabled={saving} onClick={() => decide("undecided")}>
          Undo decision
        </button>
      )}
      {error && (
        <p role="alert" className="mt-2 text-sm text-red-300">
          {error}
        </p>
      )}
    </section>
  );
}
