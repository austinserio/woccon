export type Verdict = "agree" | "disagree" | "unsure" | "idea" | "none";
export type Cite = { source: string; where: string };
export type RuleText = { id: string; text: string };
export type Said = { text: string; cites: string };

export interface Comparison {
  answer: "same" | "changed" | "possible" | "other" | "none" | "held";
  label: string;
  says: string;
  against: string[];
  more_cites: string;
  forms: { form: string; gloss: string; dialect: string; why: string; checked: boolean; cites: string }[];
  no_saraw: boolean;
}

export interface OlderForm {
  forms: { level: string; form: string; by: string }[];
  says: string;
  open: string[];
  cites: string;
}

export interface OlderDraft {
  form: string | null;
  published: boolean;
  sure: string;
  says: string;
  open: string[];
  cites: string;
  rests_on: { label: string; forms: { form: string; by: string }[] }[];
}

/** One of Lawson's words cut into its parts, in order. */
export interface DividedWord {
  form: string;
  print: string;
  gloss: string;
  parts: { letters: string; means: string; id: string; open: boolean }[]; // id: its entry on this page, if it has one
  unseen: { form: string; means: string; id: string }[]; // parts scholars read in it that the spelling doesn't show
}

export interface Item {
  id: string;
  version: string;
  kind: "suggest" | "sound" | "part" | "join" | "word" | "rest" | "lead" | "relative";
  title: string;
  heading?: string; // a piece or its relative: the spelling Woccon words have, shown first; `title` is then the worked-out form
  also?: string[]; // its other spellings
  sub: string;
  total?: number;
  spellings?: { letters: string; count: number; words: string[] }[];
  place?: string;
  standing?: string;
  print?: string; // what Lawson's 1709 book has, where the English-Woccon spelling shown differs
  words?: DividedWord[];
  known?: string; // a part nobody has explained: what has been said about it
  community?: string;
  note?: string;
  building?: boolean;
  part?: string; // a relative: the piece it belongs to
  match?: Comparison["answer"];
  rules?: RuleText[];
  cites?: Cite[];
  leads?: string[];
  catawba?: Comparison;
  older?: OlderForm | null;
  draft?: OlderDraft | null;
  claim?: string;
  against?: string[];
  chance?: string;
  settle?: string;
  how?: string;
  confidence?: string;
  ratings?: { name: string; level: string; why: string }[];
  summary?: Said;
  pieces?: {
    form: string;
    means: string;
    origin: string;
    cites: string;
    why: string;
    sounds: { sound: string; or: string[]; why: string; cites: string }[];
  }[];
  supports?: Said[];
  counts_against?: Said[];
  would_change?: string[];
  more?: { name: string; items: Said[] }[];
}

export interface Section {
  id: string;
  label: string;
  items: Item[];
}

export interface Answer {
  item_id: string;
  who: string;
  mine: boolean;
  verdict: Verdict;
  first_verdict: Verdict;
  reason: string;
  reading: string;
  source: string;
  item_changed: boolean;
  updated_at: string;
}

export type DecisionValue = "approved" | "rejected" | "agreed" | "not_agreed" | "needs_more";

export const DECIDED: Record<DecisionValue, { label: string; tone: string }> = {
  approved: { label: "Approved", tone: "text-water-mint" },
  rejected: { label: "Rejected", tone: "text-water-blue" },
  agreed: { label: "Agreed", tone: "text-water-mint" },
  not_agreed: { label: "Not agreed", tone: "text-water-blue" },
  needs_more: { label: "Needs more evidence", tone: "text-water-sky" },
};

export interface Decision {
  item_id: string;
  decision: DecisionValue;
  note: string;
  who: string;
  decided_at: string;
  item_changed: boolean;
}

export const VERDICTS: Record<Verdict, string> = {
  agree: "Agree",
  disagree: "Disagree",
  unsure: "Unsure",
  idea: "I have an idea",
  none: "No idea",
};

const RELATIVE: Record<Verdict, string> = {
  agree: "Yes, related",
  disagree: "No, chance resemblance",
  unsure: "Not sure",
  idea: "I know one",
  none: "No",
};

/** The same five answers, worded for the question that was asked. */
export function verdictLabel(item: Item | undefined, v: Verdict) {
  return (item?.kind === "relative" ? RELATIVE : VERDICTS)[v];
}

/** What an answer can be: some entries ask for an idea rather than whether something is right. */
export function verdictsFor(item: Item): Verdict[] {
  return item.kind === "word" || item.kind === "rest" || item.match === "other" ? ["idea", "none"] : ["agree", "disagree", "unsure"];
}

export function decidedLabel(item: Item, d: DecisionValue) {
  if (item.kind !== "relative" || d === "needs_more") return DECIDED[d].label;
  if (item.match === "other") return d === "agreed" ? "Relative found" : "No known relative";
  return d === "agreed" ? "Related" : "Not related";
}
