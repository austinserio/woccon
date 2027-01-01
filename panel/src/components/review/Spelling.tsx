import { RAISED } from "../../utils/spelling";
import { Printed } from "./Printed";

/** A spelling with the letters in doubt marked: [letter, in doubt]. */
export function Marked({ runs }: { runs: [string, boolean][] }) {
  return (
    <>
      {runs.map(([c, doubt], i) =>
        doubt ? (
          <b key={i} className="font-semibold text-water-mint underline decoration-2 underline-offset-[7px]">
            <Printed>{c}</Printed>
          </b>
        ) : (
          <Printed key={i}>{c}</Printed>
        )
      )}
    </>
  );
}

export function Spelling({ runs, className = "text-render-text" }: { runs: [string, boolean][]; className?: string }) {
  // The raised marks are tiny on the page, so where the doubt is about one, say which it is.
  const marks = [...new Set(runs.filter(([c, doubt]) => doubt && RAISED[c]).map(([c]) => RAISED[c]))];
  return (
    <span className="flex flex-wrap items-baseline justify-between gap-x-4">
      <span className={`min-w-0 break-words text-2xl leading-snug ${className}`}>
        <Marked runs={runs} />
      </span>
      {marks.length > 0 && <span className="font-display text-sm text-water-mint">{marks.join(", ")}</span>}
    </span>
  );
}
