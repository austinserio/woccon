import { ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { Hero, PillTabs, TabStrip } from "../ui";

export type Language = "woccon" | "catawba";
type Waiting = Partial<Record<Language, number>>;

/** Whether this area is showing what waits for review. Kept in the address, so a link can open it. */
export function useReviewMode() {
  const { canWrite } = useAuth();
  const [params, setParams] = useSearchParams();
  // Changing view starts it fresh: Browse opens on Woccon, To review on both languages.
  const setReviewing = (on: boolean) => setParams(on ? { review: "1" } : {}, { replace: true });
  return { reviewing: canWrite && params.get("review") === "1", setReviewing };
}

/** Browse and To review. The number says which language is waiting, so it can't be read as the other one's. */
export function ReviewSwitch({
  reviewing,
  onChange,
  waiting,
}: {
  reviewing: boolean;
  onChange: (on: boolean) => void;
  waiting: Waiting | number | undefined;
}) {
  const { canWrite } = useAuth();
  if (!canWrite) return null;
  const split = typeof waiting === "object" ? waiting : undefined;
  const known = split ? split.woccon !== undefined || split.catawba !== undefined : waiting !== undefined;
  const total = split ? (split.woccon ?? 0) + (split.catawba ?? 0) : (waiting as number | undefined);
  const named = split
    ? (["woccon", "catawba"] as const)
        .filter((l) => split[l])
        .map((l) => `${split[l]?.toLocaleString()} ${l === "woccon" ? "Woccon" : "Catawba"}`)
        .join(" · ")
    : "";
  return (
    <div className="mb-6">
      <TabStrip
        options={[
          { id: "browse", label: "Browse" },
          { id: "review", label: "To review", count: known ? total : undefined, countLabel: named || undefined },
        ]}
        value={reviewing ? "review" : "browse"}
        onChange={(v) => onChange(v === "review")}
      />
    </div>
  );
}

/** Everything waiting in one list, headed by language, with a filter for one of them. */
export function ReviewByLanguage({
  waiting,
  sections,
}: {
  waiting: Waiting;
  sections: Record<Language, { title: string; about: string; tip: string; reviewed?: number; children: ReactNode }>;
}) {
  const [params, setParams] = useSearchParams();
  const only = params.get("lang") as Language | null;
  const shown = (["woccon", "catawba"] as const).filter((l) => !only || l === only);
  const sum = waiting.woccon === undefined ? undefined : waiting.woccon + (waiting.catawba ?? 0);
  return (
    <>
      <div className="mb-8">
        <PillTabs
          options={[
            { id: "all", label: "All", count: sum },
            { id: "woccon", label: "Woccon", count: waiting.woccon },
            { id: "catawba", label: "Catawba", count: waiting.catawba },
          ]}
          value={only ?? "all"}
          onChange={(v) => setParams(v === "all" ? { review: "1" } : { review: "1", lang: v }, { replace: true })}
        />
      </div>
      <div className="space-y-12">
        {shown.map((l) => (
          <section key={l} aria-label={sections[l].title}>
            <LanguageHero title={sections[l].title} about={sections[l].about} tip={sections[l].tip} waiting={waiting[l]} reviewed={sections[l].reviewed} />
            {sections[l].children}
          </section>
        ))}
      </div>
    </>
  );
}

/** What is waiting in one language. With `reviewed`, the water rises as the pile goes down. */
function LanguageHero({ title, about, tip, waiting, reviewed }: { title: string; about: string; tip: string; waiting?: number; reviewed?: number }) {
  const all = (waiting ?? 0) + (reviewed ?? 0);
  return (
    <Hero title={title} count={waiting} about={about} tip={tip} level={reviewed && all ? reviewed / all : 0}>
      {!!reviewed && waiting !== undefined && (
        <p className="mt-4 text-sm text-render-text">
          {reviewed.toLocaleString()} of {all.toLocaleString()} reviewed
        </p>
      )}
    </Hero>
  );
}
