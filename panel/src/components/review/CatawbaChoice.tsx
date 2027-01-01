import { useEffect, useRef, useState } from "react";
import { CatawbaReviewItem } from "../../api";
import { RAISED, STACK, differences, doubtful } from "../../utils/spelling";
import { fetchSourceImage } from "../../utils/useSourceImage";
import type { Send } from "./CatawbaReview";
import { Printed } from "./Printed";
import { Spelling } from "./Spelling";
import { WordPicture } from "./WordPicture";

const VIEWS = ["Beside it", "Lines around", "More", "Whole page"];
/** Small marks that look alike in print, so their buttons are large and named. */
const LOOKALIKES = ["'", "·", STACK, "ʾ", "ʿ"];
/** Whole letters. */
const LETTERS = ["ʔ", "ą", "ę", "į", "ǫ", "ų", "ə", "ɛ", "ɔ", "ā", "ă", "ē", "ĕ", "ī", "ĭ", "ō", "ŏ", "ū", "ŭ"];
/** Marks that go on the letter before them: [what goes in, how it looks alone, its name]. */
const ADDED: [string, string, string][] = [
  ["\u0301", "´", "rising accent"],
  ["\u0300", "`", "falling accent"],
  ["\u0328", "˛", "hook underneath"],
];
const SMALL_KEY =
  "min-h-[36px] min-w-[36px] rounded-lg bg-water-deep/25 text-lg hover:bg-water-deep/50 disabled:opacity-40 [@media(pointer:coarse)]:min-h-[44px] [@media(pointer:coarse)]:min-w-[44px]";

/** One doubtful word at a time: the print, then the ways it has been read. A tap saves it and brings the next. */
export function CatawbaChoice({ item, next, total, saving, send }: { item: CatawbaReviewItem; next: CatawbaReviewItem[]; total: number; saving: boolean; send: Send }) {
  const [context, setContext] = useState(0);
  // The spelling just picked, while its meaning still has to be confirmed.
  const [picked, setPicked] = useState<string | null>(null);
  const [other, setOther] = useState(false);
  const [form, setForm] = useState("");
  const [english, setEnglish] = useState(item.english);
  const [fixMeaning, setFixMeaning] = useState(item.said?.verdict === "wrong" && item.said.note.includes("meaning looked"));
  const [note, setNote] = useState("");
  const field = useRef<HTMLInputElement>(null);

  useEffect(() => {
    next.forEach((i) => (["tight", 0] as const).forEach((c) => fetchSourceImage(i.id, c).catch(() => {})));
  }, []);

  const save = (f: string, meaning = english.trim() || item.english) =>
    send([{ item, verdict: "form", form: f, english: meaning, note }], `${f} saved and approved.`);
  const pick = (f: string) => (item.check_meaning && english.trim() === item.english ? setPicked(f) : save(f));
  const say = (verdict: "unsure" | "not_catawba", why = "") =>
    send(
      [{ item, verdict, note: [why, note.trim()].filter(Boolean).join(" ") }],
      verdict === "unsure" ? "Moved to Not sure." : `${item.catawba} set aside as not Catawba.`
    );

  const insert = (mark: string) => {
    const el = field.current;
    const a = el?.selectionStart ?? form.length;
    const b = el?.selectionEnd ?? a;
    setForm(form.slice(0, a) + mark + form.slice(b));
    requestAnimationFrame(() => {
      el?.focus();
      el?.setSelectionRange(a + mark.length, a + mark.length);
    });
  };

  const runs = differences(item.options);
  const question = item.ask === "which" ? "Which one is in the blue box?" : item.ask === "match" ? "Is this what is in the blue box?" : "Is this a Catawba word?";
  const button = "min-h-[56px] w-full rounded-2xl border border-water-sky/25 bg-water-abyss/40 px-4 py-2.5 text-left transition-colors hover:border-water-teal/70 hover:bg-water-abyss/80 disabled:opacity-50";

  return (
    <article className="tile word-top border-t-catawba p-4 sm:p-6">
      <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="min-w-0">
          <WordPicture id={item.id} context="tight" className="h-28 p-1.5 sm:h-44" />
          <WordPicture id={item.id} context={context} className={`mt-2 ${context ? "min-h-[7rem] sm:min-h-[11rem]" : "h-28 sm:h-44"}`} />
          <div className="mt-2 flex flex-wrap gap-1">
            {VIEWS.map((label, c) => (
              <button
                key={label}
                type="button"
                aria-pressed={context === c}
                onClick={() => setContext(c)}
                className={`rounded-full px-3 py-1 font-display text-xs transition-colors [@media(pointer:coarse)]:min-h-[44px] ${context === c ? "bg-white font-medium text-black" : "text-render-muted hover:text-white"}`}
              >
                {label}
              </button>
            ))}
          </div>
          <p className="mt-2 text-xs text-render-subtle">
            {item.source}
            {item.page && `, PDF page ${item.page}`}
          </p>
        </div>

        <div className="min-w-0">
          {picked ? (
            <>
              <h3 className="section-title">{item.meanings.length ? "Which meaning does the page give it?" : "Does the page give it this meaning?"}</h3>
              <p className="mt-2 break-words text-2xl font-semibold text-catawba"><Printed>{picked}</Printed></p>
              {!item.meanings.length && <p className="text-lg text-render-text">“{item.english}”</p>}
              <p className="mt-2 text-sm text-render-muted">Look beside or under the box. This may be a different word that looks alike.</p>
              <div className="mt-4 space-y-2">
                {item.meanings.length ? (
                  item.meanings.map((m) => (
                    <button key={m} type="button" className={`${button} text-lg`} disabled={saving} onClick={() => save(picked, m)}>
                      “{m}”
                    </button>
                  ))
                ) : (
                  <button type="button" className={`${button} font-display`} disabled={saving} onClick={() => save(picked)}>
                    Yes, that's its meaning
                  </button>
                )}
                <button type="button" className={`${button} font-display`} disabled={saving} onClick={() => say("unsure", `The box reads ${picked}, but the page gives it another meaning.`)}>
                  {item.meanings.length ? "Neither of these" : "No, it means something else"}
                </button>
                <button type="button" className={`${button} font-display`} disabled={saving} onClick={() => say("unsure", `The box reads ${picked}. Its meaning isn't clear from the page.`)}>
                  I can't tell
                </button>
                <button type="button" className="btn-text text-sm underline underline-offset-4" onClick={() => setPicked(null)}>
                  Back to the spelling
                </button>
              </div>
            </>
          ) : (
            <>
              <h3 className="section-title">{question}</h3>
              <p className="mt-1 text-render-muted">
                Listed as <span className="text-render-text">“{item.english}”</span>
              </p>
              {item.said && (
                <p className="mt-2 text-sm text-water-ice">
                  {item.said.who}: {item.said.note || "not sure"}
                </p>
              )}

              {item.why && <p className="mt-2 text-sm text-water-ice">Checked again: {item.why}</p>}

              <div className="mt-4 space-y-2">
                {item.options.map((o, n) => (
                  <div key={o}>
                    {item.ask === "which" ? (
                      <button type="button" className={button} disabled={saving} onClick={() => pick(o)} aria-label={o}>
                        <Spelling runs={runs[n]} />
                      </button>
                    ) : (
                      <>
                        <p className="mb-3 font-semibold"><Spelling runs={doubtful(o, item.others)} className="text-catawba" /></p>
                        <button type="button" className={`${button} font-display`} disabled={saving} onClick={() => pick(o)}>
                          {item.ask === "match" ? "Yes, just as printed" : "Yes, and it's spelled this way"}
                        </button>
                      </>
                    )}
                  </div>
                ))}
                {item.ask === "language" && (
                  <button type="button" className={`${button} font-display`} disabled={saving} onClick={() => say("not_catawba")}>
                    No, set it aside
                  </button>
                )}
                <button type="button" className={`${button} font-display text-render-muted`} aria-expanded={other} onClick={() => setOther(!other)}>
                  {item.ask === "which" ? "None of these, or not sure" : "Something else, or not sure"}
                </button>
              </div>

              {other && (
                <div className="mt-4 space-y-4 border-t border-water-sky/20 pt-4">
                  <div>
                    <div className="flex min-h-[32px] flex-wrap items-baseline justify-between gap-x-4 text-sm text-render-muted">
                      <label htmlFor="as-printed">Type it as printed</label>
                      {/* A text field can't set the tick over the dot, so show how the spelling will look. */}
                      {form.includes(STACK) && (
                        <span className="min-w-0 break-words">
                          Looks like <span className="text-2xl leading-none text-render-text"><Printed>{form}</Printed></span>
                        </span>
                      )}
                    </div>
                    <input
                      id="as-printed"
                      ref={field}
                      className="input-field mt-1.5 !text-xl"
                      value={form}
                      onChange={(e) => setForm(e.target.value)}
                      spellCheck={false}
                      autoCapitalize="off"
                      autoCorrect="off"
                      autoComplete="off"
                    />
                    <div className="mt-2 grid grid-cols-5 gap-1" role="group" aria-label="Small marks">
                      {LOOKALIKES.map((m) => (
                        <button key={m} type="button" onClick={() => insert(m)} className="flex min-h-[60px] min-w-0 flex-col items-center rounded-lg bg-water-deep/25 px-0.5 py-1.5 hover:bg-water-deep/50">
                          <span className="block text-4xl leading-none text-render-text">
                            <Printed>{m}</Printed>
                          </span>
                          <span className="mt-1 block font-display text-xs leading-tight text-render-muted">{RAISED[m]}</span>
                        </button>
                      ))}
                    </div>
                    <div className="mt-2 flex flex-wrap gap-1" role="group" aria-label="Letters">
                      {LETTERS.map((m) => (
                        <button key={m} type="button" onClick={() => insert(m)} className={SMALL_KEY}>
                          {m}
                        </button>
                      ))}
                    </div>
                    <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1" role="group" aria-labelledby="added-marks">
                      <span id="added-marks" className="text-sm text-render-muted">Add to the letter you just typed</span>
                      <span className="flex gap-1">
                        {ADDED.map(([m, look, name]) => (
                          <button key={m} type="button" disabled={!form} onClick={() => insert(m)} aria-label={name} title={name} className={SMALL_KEY}>
                            {/* A dotted ring where the letter goes. Drawn, because the font has no ring and the mark would land beside it. */}
                            <span className="relative inline-block h-[0.6em] w-[0.6em] rounded-full border border-dotted border-render-muted">
                              <span className="absolute -bottom-[0.112em] left-1/2 -translate-x-1/2 leading-none">{look}</span>
                            </span>
                          </button>
                        ))}
                      </span>
                    </div>
                    <button type="button" className="btn-primary mt-3" disabled={saving || !form.trim()} onClick={() => pick(form.trim())}>
                      Save this spelling
                    </button>
                  </div>
                  <label className="block text-sm text-render-muted">
                    Note (optional)
                    <input className="input-field mt-1.5" value={note} maxLength={1500} onChange={(e) => setNote(e.target.value)} />
                  </label>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" className="btn-secondary" disabled={saving} onClick={() => say("unsure")}>
                      I can't tell
                    </button>
                    <button type="button" className="btn-secondary" disabled={saving} onClick={() => say("unsure", "The picture shows a different word.")}>
                      The box is on another word
                    </button>
                    {item.ask !== "language" && (
                      <button type="button" className="btn-secondary" disabled={saving} onClick={() => say("not_catawba")}>
                        Not a Catawba word
                      </button>
                    )}
                  </div>
                </div>
              )}

              <div className="mt-4 border-t border-water-sky/20 pt-3">
                {fixMeaning ? (
                  <label className="block text-sm text-render-muted">
                    Meaning as printed, saved with the spelling you pick
                    <input className="input-field mt-1.5" value={english} maxLength={1000} onChange={(e) => setEnglish(e.target.value)} />
                  </label>
                ) : (
                  <button type="button" className="btn-text text-sm underline underline-offset-4" onClick={() => setFixMeaning(true)}>
                    The meaning is wrong
                  </button>
                )}
              </div>
            </>
          )}
        </div>
      </div>
      <p className="mt-5 text-sm text-render-muted">{total.toLocaleString()} left</p>
    </article>
  );
}
