import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, CatawbaQueue, CatawbaReviewAnswer, CatawbaReviewItem, CatawbaReviewQueue } from "../../api";
import { useReviewCounts } from "../../context/ReviewCounts";
import { EmptyState, PillTabs, Spinner } from "../ui";
import { CatawbaChoice } from "./CatawbaChoice";
import { CatawbaList } from "./CatawbaList";
import { CatawbaSkim } from "./CatawbaSkim";

type Screen = CatawbaQueue | "all";
const SIZE = { skim: 24, choice: 3, unsure: 3 };
const EMPTY: Record<CatawbaQueue, string> = {
  skim: "Nothing left to skim.",
  choice: "Nothing left to choose.",
  unsure: "Nobody is unsure about anything.",
};

export type Send = (answers: ({ item: CatawbaReviewItem } & CatawbaReviewAnswer)[], done: string) => Promise<boolean>;

/** Catawba words from sources, sorted by how much looking they need. They support reconstruction and never enter the Woccon dictionary. */
export function CatawbaReview() {
  const { counts: menu, refresh } = useReviewCounts();
  const [params, setParams] = useSearchParams();
  const asked = params.get("screen");
  const screen: Screen = asked === "choice" || asked === "unsure" || asked === "all" ? asked : "skim";
  const [source, setSource] = useState("");
  const [data, setData] = useState<CatawbaReviewQueue | null>(null);
  // Each load starts the screen fresh, even when the same word is still first.
  const [version, setVersion] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [last, setLast] = useState<{ ids: string[]; text: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const message = useRef<HTMLDivElement>(null);
  const latest = useRef(0);

  const load = useCallback(async () => {
    if (screen === "all") return;
    const mine = ++latest.current;
    const q = new URLSearchParams({ queue: screen, limit: String(SIZE[screen]) });
    if (source) q.set("document_id", source);
    try {
      const got = await api<CatawbaReviewQueue>(`/catawba-review?${q}`);
      if (mine !== latest.current) return;
      setData(got);
      setVersion(mine);
    } catch (e) {
      if (mine === latest.current) setError((e as Error).message);
    }
  }, [screen, source]);

  useEffect(() => {
    setData(null);
    setError(null);
    load();
  }, [load]);

  const open = (s: Screen) => {
    const next = new URLSearchParams(params);
    if (s === "skim") next.delete("screen");
    else next.set("screen", s);
    setSource("");
    setLast(null);
    setParams(next, { replace: true });
  };

  const send: Send = async (answers, done) => {
    setSaving(true);
    setError(null);
    try {
      const r = await api<{ saved: string[]; skipped: string[]; duplicates: number }>("/catawba-review/answers", {
        method: "POST",
        body: JSON.stringify({
          answers: answers.map(({ item, ...a }) => ({ entry_id: item.id, shown_catawba: item.catawba, shown_english: item.english, ...a })),
        }),
      });
      const n = r.skipped.length;
      const extra = r.duplicates ? ` ${r.duplicates} ${r.duplicates === 1 ? "copy" : "copies"} of the same printed word set aside.` : "";
      setLast({ ids: r.saved, text: r.saved.length ? done + extra + (n ? ` ${n} had already been changed by someone else and ${n === 1 ? "was" : "were"} left alone.` : "") : "Someone else had already answered that." });
      await load();
      refresh();
      // The next word starts at its picture, with the message and Undo above it.
      if ((message.current?.getBoundingClientRect().top ?? 100) < 72) message.current?.scrollIntoView();
      return true;
    } catch (e) {
      setError(`Not saved. ${(e as Error).message}`);
      return false;
    } finally {
      setSaving(false);
    }
  };

  const undo = async () => {
    if (!last) return;
    setSaving(true);
    setError(null);
    try {
      const r = await api<{ undone: string[] }>("/catawba-review/undo", { method: "POST", body: JSON.stringify({ ids: last.ids }) });
      setLast({ ids: [], text: r.undone.length ? `Undone. ${r.undone.length === 1 ? "The word is" : `${r.undone.length} words are`} waiting again.` : "Nothing was undone: it has been changed since." });
      await load();
      refresh();
    } catch (e) {
      setError(`Not undone. ${(e as Error).message}`);
    } finally {
      setSaving(false);
    }
  };

  const n = data?.counts;
  return (
    <div>
      <PillTabs<Screen>
        options={[
          { id: "skim", label: "Skim", count: n?.skim },
          { id: "choice", label: "Choose", count: n?.choice },
          { id: "unsure", label: "Not sure", count: n?.unsure },
          { id: "all", label: "Find a word", count: menu.catawba },
        ]}
        value={screen}
        onChange={open}
      />

      {screen === "all" ? (
        <div className="mt-5">
          <CatawbaList />
        </div>
      ) : (
        <>
          <div className="my-5 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
            <p className="max-w-xl text-[15px] leading-relaxed text-render-muted">
              {screen === "skim"
                ? "Does the typed word match the one in the blue box? Tap Wrong on any that don't. The button at the bottom then approves all the others at once. Underlined letters are where another reading differed, so look at those first."
                : screen === "choice"
                  ? "The readings of these differ, or one wasn't clear. Go by the print, not by what looks likely."
                  : "Someone looked at these and couldn't tell, or found another word in the box. A second pair of eyes may help."}
            </p>
            {!!data?.sources.length && (
              <label className="block w-full min-w-0 text-sm text-render-muted sm:w-72">
                Source
                <select className="input-field mt-1.5" value={source} onChange={(e) => setSource(e.target.value)}>
                  <option value="">All sources</option>
                  {data.sources.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.title} ({s.count.toLocaleString()})
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>

          <div ref={message} aria-live="polite" className="scroll-mt-20">
            {last && (
              <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-water-ice">
                <span>{last.text}</span>
                {last.ids.length > 0 && (
                  <button type="button" className="btn-text underline underline-offset-4" disabled={saving} onClick={undo}>
                    Undo
                  </button>
                )}
              </div>
            )}
            {error && <p className="mb-4 text-sm text-red-400">{error}</p>}
          </div>

          {!data && !error && <Spinner label="Loading…" />}
          {data && !data.items.length && <EmptyState message={source ? "Nothing left from this source." : EMPTY[screen]} />}
          {data && data.items.length > 0 &&
            (screen === "skim" ? (
              <CatawbaSkim
                key={version}
                items={data.items}
                total={data.total}
                useful={data.useful}
                saving={saving}
                send={send}
              />
            ) : (
              <CatawbaChoice key={version} item={data.items[0]} next={data.items.slice(1)} total={data.total} saving={saving} send={send} />
            ))}
        </>
      )}
    </div>
  );
}
