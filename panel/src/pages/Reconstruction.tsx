import { ReactNode, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api";
import { AnswerBox, DecisionBox, VerdictMark } from "../components/reconstruction/AnswerBox";
import { Form, ItemEvidence, Level, Print, RelativeEvidence, WordEvidence } from "../components/reconstruction/Evidence";
import { Answer, Comparison, DECIDED, decidedLabel, Decision, Item, Section, verdictLabel } from "../components/reconstruction/types";
import { StepTip } from "../components/StepTip";
import { EmptyState, PageHeader, PillTabs, Spinner, TabStrip } from "../components/ui";
import { Water } from "../components/Water";
import { useAuth } from "../context/AuthContext";
import { useReviewCounts } from "../context/ReviewCounts";

const TABS = [
  { id: "parts", label: "Word parts" },
  { id: "words", label: "Not explained yet" },
  { id: "suggested", label: "Suggested words" }, // the server sends only those whose pieces are all agreed
];

const PARTS = [
  { id: "parts", label: "Pieces" },
  { id: "relatives", label: "Relatives" },
  { id: "sounds", label: "Sounds" },
  { id: "joining", label: "How parts join" },
];

const PLACES = [
  { id: "opening", label: "Openings" },
  { id: "root", label: "Roots" },
  { id: "ending", label: "Endings" },
  { id: "number", label: "Numbers" },
];

/** The Relatives list, least settled first. */
const MATCHES: { id: Comparison["answer"]; label: string; about: string; ask?: string }[] = [
  { id: "possible", label: "Possible matches", about: "Nothing we hold settles these, so they need a linguist's eye most." },
  { id: "changed", label: "Different shape or meaning", about: "The Catawba word looks like the same piece, but it has drifted." },
  { id: "same", label: "Same piece in Catawba", about: "The shape and the meaning both fit." },
  { id: "other", label: "Catawba uses a different word", about: "We found no relative for these.", ask: "Do you know one, in any related language?" },
];

/**
 * Each step: what a reviewer is asked, what they need to know to answer, and what the step does for the language (behind the (i)).
 * Community members read without answering, so they get `read` as the heading and not `how`.
 */
const INTRO: Record<string, { ask: string; read: string; about: string; how?: string; tip: string }> = {
  suggested: {
    ask: "Is each word a fair best guess?",
    read: "Words we suggest",
    about: "We suggest these where no Woccon word was written down. Every piece in them has been agreed on. A star (*) means worked out, not recorded.",
    tip: "These fill gaps Lawson's list leaves. Your answer helps decide which ones are good enough to use. An approved word is always marked as rebuilt, never passed off as one Lawson recorded.",
  },
  sounds: {
    ask: "Is each sound right, and are its spellings believable?",
    read: "The sounds behind Lawson's spellings",
    about:
      "How John Lawson wrote each sound in 1709, counted from the words Blair Rudes gave a reading for in 2000. The computer matched letters to sounds, so a rare spelling may be a wrong match.",
    tip: "Lawson wrote Woccon by ear, with English letters. Agreeing on the sound behind each spelling tells us how the recorded words were said, and what a new word should sound like.",
  },
  parts: {
    ask: "Is each piece real, and does it mean this?",
    read: "The pieces of Woccon words",
    about: "Every piece of a Woccon word we can name, with the words that show it, the rules behind it and what Catawba and Saraw have. Words are spelled as in Rebecca Fecher's English-Woccon list, with the 1709 print beneath where it differs.",
    tip: "Lawson's list is short, so new words have to be built from parts of the words we have. When people agree a piece is real and what it means, it can be used to build missing words and help explain the ones nobody has worked out yet.",
  },
  relatives: {
    ask: "Is the Catawba word the same word in origin?",
    read: "Woccon pieces beside Catawba and Saraw",
    about: "Each Woccon piece beside its possible relatives in Catawba and Saraw.",
    how: "You don't have to judge the piece itself. An answer you give inside a piece counts here too.",
    tip: "Two words that grew from the same older word show how each language changed. That is what lets us work back to the language Woccon and Catawba both came from. A match that is only chance would lead us wrong.",
  },
  joining: {
    ask: "Does each statement hold?",
    read: "How the pieces go together",
    about: "What the approved rules say about how pieces go together.",
    tip: "Knowing the pieces isn't enough: they have to go in the right order, with the right endings. Agreeing on this keeps new words built the Woccon way, not the English or Catawba way.",
  },
  words: {
    ask: "Do you know a related word in any language, or what a part means?",
    read: "Parts and words nobody has explained yet",
    about:
      "First come parts left over in words that are otherwise explained, then whole words. Nobody has split those words or matched them to a related word in the sources we hold. Possible explanations sit under their word. None is proven, and none is used to make a word. Words are spelled as in Rebecca Fecher's English-Woccon list, with the 1709 print beneath where it differs.",
    tip: "Each of these may hide pieces we don't know about. One good explanation can give us a new piece, and a new piece can help explain other words or build missing ones.",
  },
};

const ASK: Record<Item["kind"], string> = {
  suggest: "Is it a fair best guess?",
  part: "Is it real, and does it mean this?",
  sound: "Is the sound right, and are the spellings believable?",
  join: "Does this hold?",
  word: "Can you explain this word?",
  rest: "Do you know what this part means?",
  lead: "Is this explanation likely?",
  relative: "Is it the same word in origin?",
};

const ask = (i: Item) => (i.match === "other" ? "Do you know a related word?" : ASK[i.kind]);

type Show = "all" | "open" | "answered" | "unsettled";

function download(sections: Section[], answers: Answer[]) {
  // A leading = + - or @ would run as a formula in a spreadsheet, so those cells get a quote in front.
  const cell = (v: string) => `"${(/^[=+\-@\t\r]/.test(v) ? `'${v}` : v).replace(/"/g, '""')}"`;
  const at = new Map(sections.flatMap((s) => s.items.map((i) => [i.id, { item: i, cells: [s.label, i.heading ? `${i.heading} (${i.title})` : i.title, i.sub || (i.words ?? []).map((w) => `in ${w.form}, ${w.gloss}`).join("; ")] }] as const)));
  const rows = answers.map((a) => [
    ...(at.get(a.item_id)?.cells ?? ["No longer on the page", a.item_id, ""]),
    a.who,
    verdictLabel(at.get(a.item_id)?.item, a.verdict),
    verdictLabel(at.get(a.item_id)?.item, a.first_verdict),
    a.reason,
    a.reading,
    a.source,
    a.item_changed ? "yes" : "",
    a.updated_at,
    a.item_id,
  ]);
  const head = ["Section", "Entry", "Meaning", "Who", "Answer", "First answer", "Why", "Own reading", "Source", "Entry edited since", "Saved", "Entry id"];
  const csv = "\ufeff" + [head, ...rows].map((r) => r.map(cell).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "woccon-reconstruction-answers.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** One entry in a long list: enough to know it, with the evidence and the answer inside. */
function Row({ item, hint, mine, decision, open, onToggle, children }: { item: Item; hint?: string; mine?: Answer; decision?: Decision; open: boolean; onToggle: () => void; children: ReactNode }) {
  const { canAnswer } = useAuth();
  const leads = item.leads?.length ?? 0;
  const aside = hint ?? (item.kind === "sound" ? item.spellings?.filter((s) => s.letters !== "not written").map((s) => s.letters).slice(0, 5).join(", ") : item.kind === "part" || item.kind === "rest" ? ((item.words?.length ?? 0) > 0 ? `In ${item.words!.map((w) => (w.gloss ? `${w.form} ‘${w.gloss}’` : w.form)).join(", ")}` : item.standing) : "");
  return (
    <article id={item.id} className={`panel-card scroll-mt-20 lg:scroll-mt-6 ${open ? "border-white/[0.16]" : ""}`}>
      <button type="button" aria-expanded={open} onClick={onToggle} className="flex w-full items-center gap-4 px-5 py-4 text-left">
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-baseline gap-x-3">
            <Form className={item.kind === "join" ? "text-base !font-medium leading-snug" : "text-xl"}>{item.heading || item.title}</Form>
            {item.sub && <span className="min-w-0 text-[15px] text-render-text/85">{item.sub}</span>}
          </span>
          {item.print && <Print>{item.print}</Print>}
          {item.heading && (
            <span className="mt-0.5 block text-sm text-render-muted">
              {(item.also?.length ?? 0) > 0 && `Also written ${item.also!.join(", ")}. `}Worked-out form <Form className="!font-medium">{item.title}</Form>
            </span>
          )}
          {aside && <span className="mt-0.5 block text-sm text-render-muted">{item.kind === "sound" ? `Lawson wrote ${aside}` : aside}</span>}
          {leads > 0 && (
            <span className="mt-0.5 block text-sm text-woccon">
              {leads === 1 ? "Possible explanation" : `${leads} possible explanations`}
              {canAnswer && " to judge"}
            </span>
          )}
        </span>
        {(mine || decision) && (
          <span className="flex flex-col items-end gap-0.5 text-right">
            {decision && (
              <span className={`text-sm font-medium ${decision.item_changed ? "text-water-ice" : DECIDED[decision.decision].tone}`}>
                {decision.item_changed ? "Settle again" : decidedLabel(item, decision.decision)}
              </span>
            )}
            {mine && <VerdictMark item={item} verdict={mine.verdict} />}
          </span>
        )}
        <span aria-hidden className={`text-render-muted transition-transform ${open ? "rotate-90" : ""}`}>
          ›
        </span>
      </button>
      {open && <div className="px-5 pb-6">{children}</div>}
    </article>
  );
}

/** A suggested word in the list: the word, what it means, its pieces, how sure we are. */
function WordTile({ item, mine, decision, onOpen }: { item: Item; mine?: Answer; decision?: Decision; onOpen: () => void }) {
  const { canAnswer } = useAuth();
  return (
    <button type="button" id={item.id} onClick={onOpen} className="tile flex h-full w-full flex-col p-5 text-left sm:p-6">
      <Form className="text-[28px] leading-tight">{item.title}</Form>
      <span className="mt-1 text-base text-render-text/85">{item.sub}</span>
      <span className="mb-5 mt-3 break-words text-sm leading-relaxed text-render-muted">
        {(item.pieces ?? []).map((p) => `${p.form} ‘${p.means}’`).join(" + ")}
      </span>
      <span className="mt-auto flex w-full flex-wrap items-center justify-between gap-2 border-t border-white/[0.08] pt-4">
        <Level level={item.confidence ?? ""} label="confidence" />
        {decision && !decision.item_changed ? (
          <span className={`text-sm font-medium ${DECIDED[decision.decision].tone}`}>{DECIDED[decision.decision].label}</span>
        ) : mine ? (
          <VerdictMark item={item} verdict={mine.verdict} />
        ) : canAnswer ? (
          <span className="text-sm text-render-muted">Not answered</span>
        ) : null}
      </span>
    </button>
  );
}

function Progress({ done, total, first }: { done: number; total: number; first?: boolean }) {
  return (
    <div className="mt-5 max-w-md" aria-live="polite">
      <p className="text-sm text-render-muted">
        You've answered {done} of {first ? `the first ${total}` : total}
      </p>
      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/10" aria-hidden>
        <div className="h-full rounded-full bg-render-accent transition-all" style={{ width: `${total ? (done / total) * 100 : 0}%` }} />
      </div>
    </div>
  );
}

export default function Reconstruction() {
  const { refresh } = useReviewCounts();
  const { canAnswer, isAdmin } = useAuth();
  const [params, setParams] = useSearchParams();
  const [sections, setSections] = useState<Section[] | null>(null);
  const [strongest, setStrongest] = useState<string[]>([]);
  const [answers, setAnswers] = useState<Answer[]>([]);
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const [shows, setShows] = useState<{ relatives: Show; rest: Show }>({ relatives: "open", rest: "all" }); // Relatives opens on what is left to do
  const [search, setSearch] = useState("");
  const [justSaved, setJustSaved] = useState<string[]>([]);
  const [opened, setOpened] = useState<string[]>([]);
  const [target, setTarget] = useState("");
  const [error, setError] = useState("");

  const load = () =>
    api<{ strongest: string[]; sections: Section[]; answers: Answer[]; decisions: Decision[] }>("/word-review").then((r) => {
      setSections(r.sections);
      setStrongest(r.strongest);
      setAnswers(r.answers);
      setDecisions(r.decisions);
    });

  useEffect(() => {
    load().catch(() => setError("This page couldn't load. Please reload it."));
  }, []);

  useEffect(() => {
    if (!target) return;
    document.getElementById(target)?.scrollIntoView();
    setTarget("");
  }, [target]);

  const by = useMemo(() => {
    const m = new Map<string, Answer[]>();
    for (const a of answers) m.set(a.item_id, [...(m.get(a.item_id) ?? []), a]);
    return m;
  }, [answers]);
  const myAnswer = (i: Item) => (by.get(i.id) ?? []).find((a) => a.mine);

  if (error) return <EmptyState message={error} />;
  if (!sections) return <Spinner label="Loading…" />;

  const tabs = TABS.filter((t) => sections.some((s) => s.id === t.id));
  const tab = tabs.find((t) => t.id === params.get("tab")) ?? tabs[0];
  const part = PARTS.find((p) => p.id === params.get("part")) ?? PARTS[0];
  const sectionId = tab.id === "parts" ? part.id : tab.id;
  const section = sections.find((s) => s.id === sectionId) ?? sections[0];
  const intro = INTRO[section.id];
  const list = section.id === "relatives" ? "relatives" : "rest";
  const show = canAnswer ? shows[list] : "all"; // someone who answers nothing has nothing left to do
  const setShow = (s: Show) => setShows((old) => ({ ...old, [list]: s }));

  const saved = (id: string, got: Answer[], decided: Decision[]) => {
    setAnswers((old) => [...old.filter((a) => a.item_id !== id), ...got]);
    setDecisions((old) => [...old.filter((d) => d.item_id !== id), ...decided]);
    setJustSaved((old) => [...old, id]); // stays in view so they can read the other answers
    refresh();
  };
  const decided = (id: string, got: Decision[]) => {
    setDecisions((old) => [...old.filter((d) => d.item_id !== id), ...got]);
    setJustSaved((old) => [...old, id]);
    refresh();
    load().catch(() => {}); // settling a piece can bring a suggested word back, or take one away
  };
  const go = (next: Record<string, string>) => {
    setParams(next);
    setShows((old) => ({ ...old, rest: old.rest === "unsettled" ? "all" : old.rest })); // only the pieces have it
    setJustSaved([]);
    setSearch("");
    window.scrollTo({ top: 0 });
  };

  // From a part of a divided word to that part's own entry, wherever it is listed.
  const open = (id: string) => {
    go(id.startsWith("rest:") ? { tab: "words" } : { tab: "parts", part: "parts" });
    setShows((old) => ({ ...old, rest: "all" }));
    setOpened((old) => [...old.filter((x) => x !== id), id]);
    setTarget(id);
  };

  // One suggested word at a time, on its own page.
  const at = tab.id === "suggested" ? section.items.findIndex((i) => i.id === params.get("word")) : -1;
  if (at >= 0) {
    const item = section.items[at];
    const next = section.items[at + 1];
    return (
      <article id={item.id} key={item.id}>
        <div className="flex items-center justify-between gap-3">
          <button type="button" className="btn-text" onClick={() => go({ tab: "suggested" })}>
            ‹ All suggested words
          </button>
          <span className="text-sm text-render-muted">
            {at + 1} of {section.items.length}
          </span>
        </div>
        <header className="hero mt-5">
          <Water />
          <h1 className="text-[40px] leading-tight sm:text-[56px]">
            <Form>{item.title}</Form>
          </h1>
          <p className="mt-1 text-xl text-render-text/85 sm:text-2xl">{item.sub}</p>
          <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-2">
            <Level level={item.confidence ?? ""} label="confidence" />
            <span className="text-sm text-render-muted">{item.how}</span>
          </div>
        </header>
        <WordEvidence item={item} />
        <AnswerBox item={item} answers={by.get(item.id) ?? []} question={ASK.suggest} sticky onSaved={saved} />
        <DecisionBox
          item={item}
          answers={by.get(item.id) ?? []}
          decision={decisions.find((d) => d.item_id === item.id)}
          onDecided={(got) => decided(item.id, got)}
        />
        {next && (
          <button type="button" onClick={() => go({ tab: "suggested", word: next.id })} className="tile mt-8 flex w-full items-center gap-4 p-5 text-left">
            <span className="min-w-0 flex-1">
              <span className="eyebrow block">Next word</span>
              <span className="mt-1 block text-lg">
                <Form>{next.title}</Form> <span className="text-render-muted">{next.sub}</span>
              </span>
            </span>
            <span aria-hidden className="text-render-muted">
              ›
            </span>
          </button>
        )}
      </article>
    );
  }

  const leads = new Map((sections.find((s) => s.id === "leads")?.items ?? []).map((l) => [l.id, l]));
  const rests = tab.id === "words" ? sections.find((s) => s.id === "rests")?.items ?? [] : [];
  const asked = [...rests, ...section.items];
  const linked = new Set(asked.flatMap((i) => i.leads ?? []));
  // Not explained yet: the leftover parts, then whole words. The list ends with the possible explanations that aren't about one of them.
  const entries = tab.id === "words" ? [...asked, ...[...leads.values()].filter((l) => !linked.has(l.id))] : section.items;
  const everything = tab.id === "words" ? [...asked, ...leads.values()] : section.items;

  // Pieces seen in two or more of Lawson's words come first, and are what the count is about until they're all answered.
  const start = tab.id === "parts" && part.id === "parts" ? strongest.flatMap((id) => section.items.find((i) => i.id === id) ?? []) : [];
  const starting = start.some((i) => !myAnswer(i));
  const settled = (i: Item) => decisions.find((d) => d.item_id === i.id);
  // Related or not related takes it off everyone's list, unless its evidence has changed since. Needing more evidence doesn't: answers are evidence.
  const closed = (i: Item) => i.kind === "relative" && !!settled(i) && settled(i)!.decision !== "needs_more" && !settled(i)!.item_changed;
  const counted = starting ? start : everything.filter((i) => myAnswer(i) || !closed(i));
  const pieces = new Map((sections.find((s) => s.id === "parts")?.items ?? []).map((p) => [p.id, p]));
  const relativeOf = new Map((sections.find((s) => s.id === "relatives")?.items ?? []).map((r) => [r.part, r]));

  const want = search.trim().toLowerCase();
  const nested = (i: Item) => (i.leads ?? []).flatMap((id) => leads.get(id) ?? []);
  const fits = (i: Item) =>
    show === "unsettled"
      ? (i.kind === "part" || i.kind === "relative") && (!settled(i) || settled(i)!.item_changed || justSaved.includes(i.id))
      : show === "all" || (show === "answered" ? (by.get(i.id) ?? []).length > 0 : (!myAnswer(i) && !closed(i)) || justSaved.includes(i.id));
  const words = (i: Item) => {
    const p = pieces.get(i.part ?? "") ?? i;
    const forms = i.kind === "relative" ? p.catawba?.forms.map((f) => `${f.form} ${f.gloss}`) : [];
    return [i.title, i.heading ?? "", ...(i.also ?? []), i.sub, i.print ?? "", ...(p.words ?? []).map((w) => `${w.form} ${w.print} ${w.gloss}`), ...(forms ?? [])].join(" ");
  };
  const items = entries.filter(
    (i) =>
      [i, ...nested(i)].some(fits) &&
      (!want || words(i).toLowerCase().includes(want))
  );
  // An explanation shared by several words is shown in full under the first one on the page.
  const home = new Map<string, string>();
  for (const i of items) for (const l of i.leads ?? []) if (!home.has(l)) home.set(l, i.id);

  const firstForm = (i: Item) => {
    const f = i.kind === "relative" ? pieces.get(i.part!)?.catawba?.forms[0] : undefined;
    return f && `Catawba ${f.form}${f.gloss ? ` ‘${f.gloss}’` : ""}`;
  };
  // Inside a piece the question about its relative is optional. It is the same answer as in the Relatives list.
  const besidePiece = (r: Item) => (
    <>
      {(myAnswer(r) || !closed(r)) && <AnswerBox item={r} answers={by.get(r.id) ?? []} question={ask(r)} optional onSaved={saved} />}
      <DecisionBox item={r} answers={by.get(r.id) ?? []} decision={settled(r)} readOnly onDecided={() => {}} />
    </>
  );

  const row = (i: Item) => (
    <Row
      key={i.id}
      item={i}
      hint={firstForm(i)}
      mine={myAnswer(i)}
      decision={settled(i)}
      open={opened.includes(i.id)}
      onToggle={() => setOpened((old) => (old.includes(i.id) ? old.filter((x) => x !== i.id) : [...old, i.id]))}
    >
      {i.kind === "relative" ? (
        <RelativeEvidence piece={pieces.get(i.part!)!} onGo={open} />
      ) : (
        <ItemEvidence item={i} onGo={open} relative={i.kind === "part" && relativeOf.has(i.id) ? besidePiece(relativeOf.get(i.id)!) : undefined} />
      )}
      {nested(i).map((l) =>
        home.get(l.id) === i.id ? (
          <section key={l.id} id={l.id} className="mt-2 scroll-mt-20 rounded-2xl border border-white/[0.12] p-4 sm:p-5 lg:scroll-mt-6">
            <h3 className="eyebrow">Possible explanation, not proven</h3>
            <p className="mt-2 text-lg">
              <Form>{l.title}</Form> <span className="text-render-muted">{l.sub}</span>
            </p>
            {l.print && <Print>{l.print}</Print>}
            <ItemEvidence item={l} />
            <AnswerBox item={l} answers={by.get(l.id) ?? []} question={ASK.lead} onSaved={saved} />
          </section>
        ) : (
          <p key={l.id} className="mt-2 text-[15px]">
            A possible explanation covers this word and others.{" "}
            <button
              type="button"
              className="text-woccon underline"
              onClick={() => {
                setOpened((old) => [...old, home.get(l.id)!]);
                setTarget(l.id);
              }}
            >
              See it
            </button>
          </p>
        )
      )}
      <AnswerBox item={i} answers={by.get(i.id) ?? []} question={ask(i)} onSaved={saved} />
      {(i.kind === "part" || i.kind === "relative") && (
        <DecisionBox item={i} answers={by.get(i.id) ?? []} decision={settled(i)} onDecided={(got) => decided(i.id, got)} />
      )}
    </Row>
  );

  return (
    <div>
      <PageHeader
        title="Reconstruction"
        action={
          isAdmin && answers.length > 0 ? (
            <button type="button" className="btn-secondary" onClick={() => download(sections, answers)}>
              Download answers
            </button>
          ) : undefined
        }
      />
      <TabStrip options={tabs} value={tab.id} onChange={(t) => go({ tab: t })} />
      {tab.id === "parts" && (
        <div className="mt-5">
          <PillTabs options={PARTS} value={part.id} onChange={(p) => go({ tab: "parts", part: p })} />
        </div>
      )}

      <div className="hero mt-8">
        <Water level={canAnswer && counted.length ? counted.filter(myAnswer).length / counted.length : 0} />
        <h2 className="font-display text-2xl font-medium leading-snug tracking-tight">
          {canAnswer ? intro.ask : intro.read} <StepTip step={[...TABS, ...PARTS].find((t) => t.id === section.id)!.label}>{intro.tip}</StepTip>
        </h2>
        <p className="mt-2 max-w-3xl text-[15px] leading-relaxed text-render-muted">
          {intro.about} {canAnswer && `${intro.how ? `${intro.how} ` : ""}You see other people's answers after you save your own.`}
        </p>
        {canAnswer ? (
          <Progress done={counted.filter(myAnswer).length} total={counted.length} first={starting} />
        ) : (
          <p className="mt-4 text-sm text-render-text">You can read everything here. Linguists and language workers give the answers.</p>
        )}
      </div>

      {section.id !== "suggested" && (
        <div className="mt-7 flex flex-col gap-3 sm:flex-row">
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Find a word or meaning"
            aria-label="Find a word or meaning"
            className="input-field sm:max-w-xs"
          />
          {canAnswer && <select
            value={show}
            onChange={(e) => {
              setShow(e.target.value as Show);
              setJustSaved([]);
            }}
            aria-label="Which entries to show"
            className="input-field sm:w-auto"
          >
            <option value="all">All entries</option>
            <option value="open">Ones I haven't answered</option>
            <option value="answered">Ones with answers</option>
            {isAdmin && (section.id === "parts" || section.id === "relatives") && (
              <option value="unsettled">{section.id === "parts" ? "Pieces" : "Relatives"} not settled</option>
            )}
          </select>}
        </div>
      )}

      {section.id === "suggested" ? (
        <ul className="mt-8 grid gap-4 sm:grid-cols-2">
          {section.items.map((i) => (
            <li key={i.id}>
              <WordTile
                item={i}
                mine={myAnswer(i)}
                decision={decisions.find((d) => d.item_id === i.id)}
                onOpen={() => go({ tab: "suggested", word: i.id })}
              />
            </li>
          ))}
        </ul>
      ) : section.id === "parts" || section.id === "relatives" ? (
        (section.id === "relatives"
          ? MATCHES.map((m) => ({ ...m, about: canAnswer && m.ask ? `${m.about} ${m.ask}` : m.about, here: items.filter((i) => i.match === m.id) }))
          : [
          {
            id: "start",
            label: "Start with these",
            about: "Each one is in two or more of Lawson's words. The more of these people agree on, the less is left to explain in the rest.",
            here: start.filter((i) => items.includes(i)),
          },
          ...PLACES.map((p) => ({ ...p, label: `Other ${p.label.toLowerCase()}`, about: "", here: items.filter((i) => i.place === p.id && !strongest.includes(i.id)) })),
            ]
        ).map((p) =>
          p.here.length ? (
            <section key={p.id} className="mt-9">
              <h2 className="section-title flex items-center gap-2">
                {p.label}
                <span className="count-pill">{p.here.length}</span>
              </h2>
              {p.about && <p className="mt-2 max-w-3xl text-[15px] leading-relaxed text-render-muted">{p.about}</p>}
              <div className="mt-4 space-y-2.5">{p.here.map(row)}</div>
            </section>
          ) : null
        )
      ) : (
        [
          { id: "rests", label: "Parts of words", here: items.filter((i) => i.kind === "rest") },
          { id: "whole", label: rests.length ? "Whole words" : "", here: items.filter((i) => i.kind !== "rest") },
        ].map((g) =>
          g.here.length ? (
            <section key={g.id} className="mt-7">
              {g.label && (
                <h2 className="section-title mb-4 flex items-center gap-2">
                  {g.label}
                  <span className="count-pill">{g.here.length}</span>
                </h2>
              )}
              <div className="space-y-2.5">{g.here.map(row)}</div>
            </section>
          ) : null
        )
      )}
      {items.length === 0 && <EmptyState message={section.id === "relatives" && show === "open" && !want ? "Nothing left for you here. Choose All entries to look back." : "Nothing matches."} />}
    </div>
  );
}
