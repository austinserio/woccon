const BADGE_STYLES: Record<string, string> = {
  vocabulary: "bg-water-teal/15 text-water-mint border-water-teal/40",
  grammar: "bg-water-sky/10 text-water-sky border-water-sky/30",
  pronunciation: "bg-water-blue/10 text-water-blue border-water-blue/35",
  cultural: "bg-water-deep/40 text-water-ice border-water-sky/45",
};

const BADGE_LABELS: Record<string, string> = {
  vocabulary: "Vocabulary",
  grammar: "Grammar",
  pronunciation: "Pronunciation",
  cultural: "Culture",
};

export type ExtractedCounts = {
  vocabulary?: number;
  grammar?: number;
  pronunciation?: number;
  cultural?: number;
};

export function ExtractionBadges({ extracted }: { extracted?: ExtractedCounts | null }) {
  if (!extracted) return null;

  const items = (Object.keys(BADGE_LABELS) as Array<keyof typeof BADGE_LABELS>).filter(
    (key) => (extracted[key] ?? 0) > 0
  );
  if (!items.length) return null;

  return (
    <div className="flex flex-wrap items-center gap-1.5 mt-2">
      {items.map((key) => (
        <span
          key={key}
          className={`badge border text-xs ${BADGE_STYLES[key]}`}
          title={`${extracted[key]} item${extracted[key] === 1 ? "" : "s"}`}
        >
          {BADGE_LABELS[key]}
          <span className="opacity-70 ml-1">{extracted[key]}</span>
        </span>
      ))}
    </div>
  );
}
