import { useEffect, useRef, useState } from "react";
import { CatawbaReviewItem } from "../../api";
import type { Send } from "./CatawbaReview";
import { doubtful } from "../../utils/spelling";
import { Marked } from "./Spelling";
import { WordPicture } from "./WordPicture";

type Flag = { spelling: boolean; meaning: boolean; note: string };

/**
 * A page of words whose readings agree, each under its own print. Everything is taken as right except what is marked
 * wrong, so the button that says so waits until every word has been on screen with its picture.
 */
export function CatawbaSkim({ items, total, useful, saving, send }: { items: CatawbaReviewItem[]; total: number; useful: number; saving: boolean; send: Send }) {
  const [flags, setFlags] = useState<Record<string, Flag>>({});
  const [seen, setSeen] = useState<Set<string>>(new Set());
  const [pictures, setPictures] = useState<Record<string, boolean>>({});
  const list = useRef<HTMLUListElement>(null);

  useEffect(() => {
    const obs = new IntersectionObserver(
      (entries) => {
        const now = entries.filter((e) => e.isIntersecting).map((e) => (e.target as HTMLElement).dataset.id!);
        if (now.length) setSeen((old) => new Set([...old, ...now]));
      },
      { threshold: 0.6 }
    );
    list.current?.querySelectorAll("[data-id]").forEach((el) => obs.observe(el));
    return () => obs.disconnect();
  }, []);

  // A word without its picture can't be confirmed; it stays waiting.
  const right = items.filter((i) => !flags[i.id] && pictures[i.id]);
  const wrong = items.filter((i) => flags[i.id]);
  const noPicture = items.filter((i) => pictures[i.id] === false && !flags[i.id]).length;
  const waiting = items.filter((i) => !seen.has(i.id) || pictures[i.id] === undefined);
  const left = waiting.length;
  const set = (id: string, f: Flag | null) =>
    setFlags(({ [id]: _, ...rest }) => (f ? { ...rest, [id]: f } : rest));

  const save = () =>
    send(
      [
        ...right.map((item) => ({ item, verdict: "match" as const })),
        ...wrong.map((item) => {
          const f = flags[item.id];
          const what = [f.spelling && "spelling", f.meaning && "meaning"].filter(Boolean).join(" and ");
          return { item, verdict: "wrong" as const, note: [what && `The ${what} looked wrong.`, f.note.trim()].filter(Boolean).join(" ") };
        }),
      ],
      [right.length && `${right.length} approved.`, wrong.length && `${wrong.length} moved to Choose.`].filter(Boolean).join(" ")
    );

  return (
    <>
      <ul ref={list} className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {items.map((i) => (
          <SkimCard
            key={i.id}
            item={i}
            flag={flags[i.id]}
            ready={seen.has(i.id) && !!pictures[i.id]}
            onFlag={(f) => set(i.id, f)}
            onPicture={(ok) => setPictures((old) => ({ ...old, [i.id]: ok }))}
          />
        ))}
      </ul>
      <div className="sticky bottom-3 z-10 mt-5 rounded-2xl border border-water-sky/25 bg-render-surface/95 p-3 shadow-card backdrop-blur sm:flex sm:items-center sm:justify-between sm:gap-4 sm:px-5">
        <p className="mb-2 text-sm text-render-muted sm:mb-0">
          {total.toLocaleString()} left
          {useful > 0 && <span className="hidden sm:inline">, {useful.toLocaleString()} of them with a meaning Woccon also has. The ones that matter most for Woccon come first</span>}
          {noPicture > 0 && `. ${noPicture} without a picture will stay waiting`}
        </p>
        <button
          type="button"
          className={`${left ? "btn-secondary" : "btn-primary"} w-full shrink-0 sm:w-auto`}
          disabled={saving || !(left + right.length + wrong.length)}
          onClick={left ? () => list.current?.querySelector(`[data-id="${waiting[0].id}"]`)?.scrollIntoView({ block: "center" }) : save}
        >
          {saving
            ? "Saving…"
            : left > 0
              ? `Look at ${left} more to approve`
              : !wrong.length
                ? `Approve all ${right.length}`
                : right.length
                  ? `Approve ${right.length}, send ${wrong.length} to Choose`
                  : `Send ${wrong.length} to Choose`}
        </button>
      </div>
    </>
  );
}

function SkimCard({ item, flag, ready, onFlag, onPicture }: { item: CatawbaReviewItem; flag?: Flag; ready: boolean; onFlag: (f: Flag | null) => void; onPicture: (ok: boolean) => void }) {
  const [context, setContext] = useState(0);
  const tick = (k: "spelling" | "meaning") => flag && onFlag({ ...flag, [k]: !flag[k] });
  return (
    <li
      data-id={item.id}
      className={`tile word-top flex min-w-0 flex-col p-3 ${flag ? "border-water-sky border-t-water-sky hover:border-water-sky" : "border-t-catawba"}`}
    >
      <WordPicture id={item.id} context="tight" onReady={onPicture} className="h-28 p-1" />
      <WordPicture id={item.id} context={context} className={`mt-1.5 ${context ? "min-h-[5.5rem]" : "h-[5.5rem]"}`} />
      <div className="mt-3 flex flex-1 items-start justify-between gap-3 px-1">
        <div className="min-w-0">
          <p className="break-words text-2xl font-semibold leading-snug text-catawba"><Marked runs={doubtful(item.catawba, item.others)} /></p>
          <p className="break-words text-base text-render-text">{item.english}</p>
        </div>
        <button
          type="button"
          aria-pressed={!!flag}
          aria-label={`Wrong: ${item.catawba}, ${item.english}`}
          onClick={() => onFlag(flag ? null : { spelling: true, meaning: false, note: "" })}
          className={`btn-secondary shrink-0 ${flag ? "!bg-water-sky !text-water-ink" : ""}`}
        >
          Wrong
        </button>
      </div>
      {flag && (
        <div className="mt-3 space-y-2 px-1">
          <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-render-text">
            {(["spelling", "meaning"] as const).map((k) => (
              <label key={k} className="flex min-h-[44px] items-center gap-2 sm:min-h-[32px]">
                <input type="checkbox" checked={flag[k]} onChange={() => tick(k)} />
                {k === "spelling" ? "The spelling" : "The meaning"}
              </label>
            ))}
          </div>
          <input
            className="input-field"
            value={flag.note}
            maxLength={1500}
            onChange={(e) => onFlag({ ...flag, note: e.target.value })}
            placeholder="What do you see? (optional)"
            aria-label="What do you see?"
          />
        </div>
      )}
      <div className="mt-2 flex flex-wrap items-center justify-between gap-x-3 px-1 text-xs text-render-subtle">
        <span>
          {item.source}
          {item.page && `, PDF page ${item.page}`}
        </span>
        <button type="button" className="btn-text !text-xs underline underline-offset-4" onClick={() => setContext(context ? 0 : 1)}>
          {context ? "Fewer lines" : "More lines"}
        </button>
      </div>
      <p className={`px-1 pt-1 font-display text-xs ${flag ? "text-water-ice" : "text-water-mint"}`}>
        {flag ? "Goes to Choose, not approved" : ready ? "✓ Ready to approve" : "\u00a0"}
      </p>
      {item.look_twice && <p className="px-1 pt-1 text-xs text-water-ice">Look twice: only one reader saw it this way, or its meaning isn't printed beside it.</p>}
    </li>
  );
}
