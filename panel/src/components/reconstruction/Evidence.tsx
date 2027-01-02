import { ReactNode, useState } from "react";
import { Comparison, DividedWord, Item, OlderDraft, OlderForm, Said } from "./types";

type Piece = NonNullable<Item["pieces"]>[number];

const LEVELS = ["very low", "low", "medium", "high"];

/** Four steps, so "Low" can be seen as well as read. */
export function Level({ level, label }: { level: string; label?: string }) {
  const n = LEVELS.indexOf(level.toLowerCase()) + 1;
  // Surer is nearer the surface: brighter.
  const color = ["bg-water-deep", "bg-water-sky", "bg-water-teal", "bg-water-mint"][n - 1] ?? "bg-water-deep";
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap text-sm">
      <span className="flex gap-1" aria-hidden>
        {LEVELS.map((l, i) => (
          <span key={l} className={`h-1.5 w-4 rounded-full ${i < n ? color : "bg-white/15"}`} />
        ))}
      </span>
      <span>
        <span className="font-medium text-render-text">{level}</span>
        {label && <span className="text-render-muted"> {label}</span>}
      </span>
    </span>
  );
}

/** A form with its star set back: the star means worked out, not recorded. */
export function Form({ children, className = "" }: { children: string; className?: string }) {
  const star = children.startsWith("*");
  return (
    <span className={`break-words font-semibold ${className}`}>
      {star && <span className="font-normal text-render-subtle">*</span>}
      {star ? children.slice(1) : children}
    </span>
  );
}

function origin(p: Piece) {
  if (/catawba/i.test(p.origin)) return { label: "Worked out from Catawba", text: "text-catawba", line: "border-t-catawba", fill: "bg-catawba/10" };
  if (/community/i.test(p.origin)) return { label: "Community word list", text: "text-community", line: "border-t-community", fill: "bg-community/10" };
  if (/lawson/i.test(p.origin)) return { label: "Lawson, 1709", text: "text-woccon", line: "border-t-woccon", fill: "bg-[#0a2b36]" };
  return { label: p.origin, text: "text-render-muted", line: "border-t-white/30", fill: "bg-white/5" };
}

/** The word as a sum of its pieces, each coloured by where it comes from. */
export function Pieces({ pieces }: { pieces: Piece[] }) {
  return (
    <ol className="flex flex-col items-stretch gap-2 sm:flex-row sm:flex-wrap">
      {pieces.map((p, i) => {
        const o = origin(p);
        return (
          <li key={i} className="contents">
            {i > 0 && (
              <span aria-hidden className="self-center font-display text-xl leading-none text-render-subtle">
                +
              </span>
            )}
            <div className={`min-w-0 flex-1 rounded-xl border-t-[3px] ${o.fill} px-4 pb-4 pt-3 sm:min-w-[9rem] ${o.line}`}>
              <p className="text-2xl">
                <Form>{p.form}</Form>
              </p>
              <p className="mt-0.5 text-[15px] text-render-text">{p.means}</p>
              <p className={`mt-2 text-xs ${o.text}`}>{o.label}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

export function Cites({ children }: { children?: string }) {
  return children ? <span className="mt-1 block break-words text-xs leading-relaxed text-render-subtle">{children}</span> : null;
}

/** Points for or against: the first three, with the rest one tap away. */
export function Points({ title, tone, items }: { title: string; tone: "for" | "against"; items: Said[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? items : items.slice(0, 3);
  const dot = tone === "for" ? "bg-water-teal" : "bg-water-blue";
  return (
    <section className="glass min-w-0 p-5 sm:p-6">
      <h3 className="flex items-center gap-2 font-display text-lg font-medium">
        <span aria-hidden className={`h-2.5 w-2.5 rounded-full ${dot}`} />
        {title}
        <span className="count-pill">{items.length}</span>
      </h3>
      <ul className="mt-3 divide-y divide-white/[0.08]">
        {shown.map((s) => (
          <li key={s.text} className="break-words py-3 text-[15px] leading-relaxed first:pt-0 last:pb-0">
            {s.text}
            <Cites>{s.cites}</Cites>
          </li>
        ))}
      </ul>
      {items.length > 3 && (
        <button type="button" className="btn-secondary mt-4" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? "Show fewer" : `Show ${items.length - 3} more`}
        </button>
      )}
    </section>
  );
}

/** A row that opens: what is inside is named, so nobody has to open it to find out. */
export function Fold({ title, hint, children, open }: { title: string; hint?: string; children: ReactNode; open?: boolean }) {
  return (
    <details open={open} className="group border-t border-white/[0.08]">
      <summary className="flex min-h-[56px] items-center gap-3 py-3 hover:text-white">
        <span className="min-w-0 flex-1">
          <span className="font-display text-base font-medium">{title}</span>
          {hint && <span className="block text-sm text-render-muted">{hint}</span>}
        </span>
        <span aria-hidden className="text-render-muted transition-transform group-open:rotate-90">
          ›
        </span>
      </summary>
      <div className="pb-5">{children}</div>
    </details>
  );
}

function plural(n: number, one: string, many = `${one}s`) {
  return `${n} ${n === 1 ? one : many}`;
}

/** Everything on one suggested word, most important first. */
export function WordEvidence({ item }: { item: Item }) {
  const pieces = item.pieces ?? [];
  const open = pieces.flatMap((p) => p.sounds).filter((s) => s.or.length > 0).length;
  return (
    <>
      <section className="mt-8">
        <h3 className="eyebrow mb-3">{pieces.length > 1 ? "How it's put together" : "Where it comes from"}</h3>
        <Pieces pieces={pieces} />
        {item.summary && (
          <p className="mt-8 max-w-3xl text-base leading-relaxed">
            {item.summary.text}
            <Cites>{item.summary.cites}</Cites>
          </p>
        )}
      </section>

      <div className="relative isolate mt-9 grid items-start gap-4 md:grid-cols-2">
        <span aria-hidden className="absolute -left-4 top-6 -z-10 h-40 w-1/2 rounded-full bg-water-teal/20 blur-3xl" />
        <span aria-hidden className="absolute bottom-6 right-0 -z-10 h-40 w-1/2 rounded-full bg-water-blue/20 blur-3xl" />
        <Points title="For it" tone="for" items={item.supports ?? []} />
        <Points title="Against it" tone="against" items={item.counts_against ?? []} />
      </div>

      <div className="mt-8 border-b border-white/[0.08]">
        <Fold title="How sure we are" hint={item.ratings?.slice(1).map((r) => `${r.name}: ${r.level.toLowerCase()}`).join(". ")}>
          <ul className="space-y-4">
            {item.ratings?.map((r) => (
              <li key={r.name} className="text-[15px]">
                <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
                  <span className="font-medium">{r.name}</span>
                  <Level level={r.level} />
                </div>
                <p className="mt-1 text-render-muted">{r.why}.</p>
              </li>
            ))}
            <li className="text-sm text-render-muted">Medium is the most any of these can get, because none was written down.</li>
          </ul>
        </Fold>
        <Fold
          title="Every piece and sound, with its source"
          hint={[plural(pieces.length, "piece"), open ? `${plural(open, "sound")} not settled` : ""].filter(Boolean).join(", ")}
        >
          <ul className="space-y-6">
            {pieces.map((p, i) => (
              <li key={i} className="text-[15px] leading-relaxed">
                <p>
                  <Form className="text-lg">{p.form}</Form> <span className="text-render-muted">‘{p.means}’, {p.origin}</span>
                </p>
                {p.why && <p className="break-words">{p.why}</p>}
                <Cites>{p.cites}</Cites>
                {p.sounds.length > 0 && (
                  <ul className="mt-3 space-y-3 border-l border-white/10 pl-4">
                    {p.sounds.map((s, j) => (
                      <li key={j} className="grid grid-cols-[3rem,1fr] gap-2">
                        <Form className="text-lg">{s.sound}</Form>
                        <span className="min-w-0 break-words">
                          {s.or.length > 0 && <span className="block text-water-ice">Not settled, could be {s.or.join(" or ")}</span>}
                          {s.why}
                          <Cites>{s.cites}</Cites>
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        </Fold>
        <Fold title="What would change it" hint={plural(item.would_change?.length ?? 0, "thing")}>
          <ul className="list-disc space-y-2 pl-5 text-[15px] leading-relaxed">{item.would_change?.map((w) => <li key={w}>{w}</li>)}</ul>
        </Fold>
        {item.more?.map((m) => (
          <Fold key={m.name} title={m.name} hint={m.items.length > 1 ? plural(m.items.length, "entry", "entries") : undefined}>
            <ul className="space-y-4 text-[15px] leading-relaxed">
              {m.items.map((s) => (
                <li key={s.text} className="break-words">
                  {s.text}
                  <Cites>{s.cites}</Cites>
                </li>
              ))}
            </ul>
          </Fold>
        ))}
      </div>
    </>
  );
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-6">
      <h3 className="eyebrow mb-2.5">{title}</h3>
      {children}
    </section>
  );
}

const DIALECT: Record<string, string> = { saraw: "Saraw", saraw_speaker: "Likely Saraw", esaw: "Esaw" };

/** The sister language's words for the same piece. Always below the Woccon evidence, and never offered as Woccon. */
function CatawbaMatch({ match }: { match: Comparison }) {
  return (
    <Block title="In Catawba and Saraw">
      <div className="rounded-xl border-l-[3px] border-l-catawba bg-catawba/[0.07] px-4 py-4 sm:px-5">
        <p className="font-medium text-catawba">{match.label}</p>
        <p className="mt-1">{match.says}</p>
        {match.forms.length > 0 && (
          <ul className="mt-3 divide-y divide-white/[0.08]">
            {match.forms.map((f) => (
              <li key={f.form + f.cites} className="py-2.5">
                <span className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  <span className="break-words text-lg font-semibold">{f.form}</span>
                  {DIALECT[f.dialect] && <span className="badge border border-catawba/50 text-catawba">{DIALECT[f.dialect]}</span>}
                  <span className="min-w-0 break-words">{f.gloss}</span>
                </span>
                <Cites>{f.checked ? f.cites : `${f.cites} (read once, not double-checked)`}</Cites>
              </li>
            ))}
          </ul>
        )}
        {match.against.length > 0 && (
          <>
            <p className="mt-3 text-sm font-medium">Keep in mind</p>
            <ul className="mt-1 list-disc space-y-1.5 pl-5">
              {match.against.map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>
          </>
        )}
        {match.more_cites && <Cites>{`Also from ${match.more_cites}`}</Cites>}
        {match.forms.some((f) => f.dialect === "saraw_speaker") && (
          <p className="mt-3 text-sm text-render-muted">
            Likely Saraw: told by Sally or Margaret Brown, who spoke mostly Saraw but used Esaw words too.
          </p>
        )}
        {match.no_saraw && <p className="mt-3 text-sm text-render-muted">We found no Saraw form for this one.</p>}
        {["same", "changed", "possible"].includes(match.answer) && (
          <p className="mt-3 text-sm text-render-muted">
            A match isn't always separate proof. Rudes and Carter read many of Lawson's words by comparing them with Catawba.
          </p>
        )}
      </div>
    </Block>
  );
}

/** Our own draft, set apart from what scholars published, with the records it rests on. */
function Draft({ draft }: { draft: OlderDraft }) {
  return (
    <div className="rounded-xl border border-dashed border-white/20 px-4 py-4 sm:px-5">
      <p className="font-medium">{!draft.form ? draft.sure : draft.published ? "The published form, checked against our records" : "Our draft, for linguists to judge"}</p>
      {draft.form && <Form className="mt-2 block text-lg">{draft.form}</Form>}
      {draft.form && <p className="text-sm text-render-muted">{draft.sure}</p>}
      <p className="mt-3 text-sm font-medium">{draft.form ? "Why this form" : "Why not"}</p>
      <p className="mt-1">{draft.says}</p>
      {draft.rests_on.length > 0 && (
        <dl className="mt-3 space-y-2.5">
          {draft.rests_on.map((r) => (
            <div key={r.label}>
              <dt className="text-sm text-render-muted">{r.label}</dt>
              {r.forms.map((f) => (
                <dd key={f.form + f.by} className="flex flex-wrap items-baseline gap-x-3">
                  <span className="break-words font-semibold">{f.form}</span>
                  {f.by && <Cites>{f.by}</Cites>}
                </dd>
              ))}
            </div>
          ))}
        </dl>
      )}
      <p className="mt-3 text-sm font-medium">Still open</p>
      <ul className="mt-1 list-disc space-y-1.5 pl-5">
        {draft.open.map((o) => (
          <li key={o}>{o}</li>
        ))}
      </ul>
      <Cites>{draft.cites}</Cites>
    </div>
  );
}

/** The word both languages come from: what scholars have published, then our own draft, never mixed. */
function Older({ older, draft }: { older?: OlderForm | null; draft?: OlderDraft | null }) {
  return (
    <Block title="The older form">
      {older ? (
        <div className="rounded-xl border-l-[3px] border-l-water-sky bg-water-sky/[0.07] px-4 py-4 sm:px-5">
          <p className="font-medium text-water-sky">Proposed by scholars, not recorded</p>
          <ul className="mt-2 divide-y divide-white/[0.08]">
            {older.forms.map((f) => (
              <li key={f.level + f.form} className="py-2.5">
                <Form className="text-lg">{f.form}</Form>
                <span className="block text-sm text-render-muted">{f.level}</span>
                <Cites>{f.by}</Cites>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-sm font-medium">What it rests on</p>
          <p className="mt-1">{older.says}</p>
          <p className="mt-3 text-sm font-medium">Still open</p>
          <ul className="mt-1 list-disc space-y-1.5 pl-5">
            {older.open.map((o) => (
              <li key={o}>{o}</li>
            ))}
          </ul>
          <Cites>{older.cites}</Cites>
        </div>
      ) : (
        !draft && <p className="text-render-muted">Not worked out yet. That comes after people agree on the piece.</p>
      )}
      {draft && (
        <div className={older ? "mt-4" : ""}>
          <Draft draft={draft} />
        </div>
      )}
    </Block>
  );
}

/** Lawson's spellings of a sound, longest bar first. */
function Spellings({ item }: { item: Item }) {
  const top = Math.max(...(item.spellings ?? []).map((s) => s.count));
  return (
    <ul className="space-y-3">
      {item.spellings?.map((s) => (
        <li key={s.letters} className="grid grid-cols-[6.5rem,1fr] items-baseline gap-3">
          <span className={s.letters === "not written" ? "text-sm text-render-muted" : "text-lg font-semibold"}>{s.letters}</span>
          <span className="min-w-0">
            <span className="flex items-center gap-2">
              <span aria-hidden className="h-1.5 rounded-full bg-render-accent" style={{ width: `${(s.count / top) * 60}%`, opacity: 0.45 + 0.55 * (s.count / top) }} />
              <span className="font-mono text-xs text-render-muted">{s.count}</span>
            </span>
            <span className="mt-1 block break-words text-sm text-render-muted">{s.words.join(", ")}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

/** What the 1709 book has, under the community's spelling of the same word. */
export function Print({ children }: { children: string }) {
  return <span className="block w-full break-words text-sm font-normal text-render-muted">{children}</span>;
}

/** The whole word as a sum of its parts. The entry's own part is lit, a part nobody has explained is dashed, and the rest open their own entries. */
function Divided({ word, own, onGo }: { word: DividedWord; own?: string; onGo?: (id: string) => void }) {
  return (
    <>
      <ol className="mt-2.5 flex flex-wrap items-stretch gap-1.5">
        {word.parts.map((p, i) => {
          const mine = p.id === own;
          const box = `block h-full w-full rounded-xl border px-3 py-2 text-left ${
            mine ? "border-woccon bg-[#0a2b36]" : p.open ? "border-dashed border-water-ice/50" : "border-white/[0.12] bg-white/[0.03]"
          }`;
          const inside = (
            <>
              <span className={`block text-lg font-semibold leading-snug ${mine ? "text-woccon" : ""}`}>{p.letters}</span>
              <span className={`block text-sm leading-snug ${p.open ? "text-water-ice" : "text-render-muted"}`}>{p.open ? "not explained" : p.means}</span>
            </>
          );
          return (
            <li key={i} className="flex max-w-full items-stretch gap-1.5">
              {i > 0 && (
                <span aria-hidden className="self-center font-display text-lg leading-none text-render-subtle">
                  +
                </span>
              )}
              <span className="min-w-[3.5rem] max-w-[13rem]">
                {p.id && !mine && onGo ? (
                  <button type="button" onClick={() => onGo(p.id)} aria-label={`Open ${p.letters}, ${p.open ? "not explained" : p.means}`} className={`${box} transition-colors hover:border-white/40`}>
                    {inside}
                  </button>
                ) : (
                  <span className={box}>{inside}</span>
                )}
              </span>
            </li>
          );
        })}
      </ol>
      {word.unseen.map((u) => (
        <p key={u.id} className="mt-2 text-sm text-render-muted">
          {u.id === own ? "Scholars read this piece here too, but" : `Scholars also read ${u.form} here (${u.means}), but`} Lawson's spelling doesn't show it.
        </p>
      ))}
    </>
  );
}

function LawsonWords({ words, own, title = "Lawson's words that have it", onGo }: { words?: Item["words"]; own?: string; title?: string; onGo?: (id: string) => void }) {
  if (!words?.length) return null;
  return (
    <Block title={title}>
      <ul className="divide-y divide-white/[0.08]">
        {words.map((w) => (
          <li key={w.form} className="py-4 first:pt-0">
            <p className="flex flex-wrap items-baseline gap-x-3">
              <span className="text-lg font-semibold">{w.form}</span>
              {w.gloss && <span>{w.gloss}</span>}
              {w.print && <Print>{w.print}</Print>}
            </p>
            {(w.parts.length > 1 || w.unseen.length > 0) && <Divided word={w} own={own} onGo={onGo} />}
          </li>
        ))}
      </ul>
    </Block>
  );
}

/** What is needed to judge a relative, and nothing else: Lawson's words with the piece, and the sister language's words beside them. */
export function RelativeEvidence({ piece, onGo }: { piece: Item; onGo?: (id: string) => void }) {
  return (
    <div className="text-[15px] leading-relaxed">
      <LawsonWords words={piece.words} own={piece.id} onGo={onGo} />
      {piece.catawba && <CatawbaMatch match={piece.catawba} />}
    </div>
  );
}

/** What stands behind a piece, a sound, a joining rule or a possible explanation. `relative` is the question about its Catawba match. */
export function ItemEvidence({ item, relative, onGo }: { item: Item; relative?: ReactNode; onGo?: (id: string) => void }) {
  const rules = item.rules ?? [];
  const cites = item.cites ?? [];
  return (
    <div className="text-[15px] leading-relaxed">
      {item.claim && <p className="mt-3 max-w-3xl text-base">{item.claim}</p>}
      {item.building === false && (
        <Block title="Not used to build new words yet">
          <p>{item.note}</p>
        </Block>
      )}
      {item.spellings && (
        <Block title={`How Lawson wrote it, ${item.total} times in all`}>
          <Spellings item={item} />
        </Block>
      )}
      <LawsonWords words={item.words} own={item.id} title={item.kind === "rest" ? "The word it's in" : undefined} onGo={onGo} />
      {item.known && (
        <Block title="What is known">
          <p className="max-w-3xl">{item.known}</p>
        </Block>
      )}
      {item.community && (
        <Block title="In the community word list or guide">
          <p>{item.community}</p>
        </Block>
      )}
      {item.note && item.building !== false && (
        <Block title="Note">
          <p>{item.note}</p>
        </Block>
      )}
      {item.catawba && <CatawbaMatch match={item.catawba} />}
      {relative}
      {item.kind === "part" && item.catawba?.answer !== "held" && <Older older={item.older} draft={item.draft} />}
      {item.against && item.against.length > 0 && (
        <Block title="Against it">
          <ul className="list-disc space-y-1.5 pl-5">
            {item.against.map((a) => (
              <li key={a}>{a}</li>
            ))}
          </ul>
        </Block>
      )}
      {item.chance && (
        <Block title="Could it be luck?">
          <p>{item.chance}</p>
        </Block>
      )}
      {item.settle && (
        <Block title="What would settle it">
          <p>{item.settle}</p>
        </Block>
      )}
      {(rules.length > 0 || cites.length > 0) && (
        <div className="mt-6 border-b border-white/[0.08]">
          {rules.length > 0 && (
            <Fold title={`${plural(rules.length, "approved rule")} behind it`}>
              <ul className="space-y-4">
                {rules.map((r) => (
                  <li key={r.id} className="whitespace-pre-line break-words">
                    {r.text}
                  </li>
                ))}
              </ul>
            </Fold>
          )}
          {cites.length > 0 && (
            <Fold title={plural(cites.length, "source page or entry", "source pages or entries")}>
              <ul className="space-y-2 text-sm">
                {cites.map((c) => (
                  <li key={c.source + c.where} className="break-words">
                    {c.source}: {c.where}
                  </li>
                ))}
              </ul>
            </Fold>
          )}
        </div>
      )}
    </div>
  );
}
