import { Fragment } from "react";
import { STACK, letters } from "../../utils/spelling";

/**
 * A spelling drawn the way it is printed: the stress tick leans, and Speck sets it right above the length dot, while
 * the stored characters ('·) would sit side by side. Only the drawing changes; copying gives the stored characters.
 */
export function Printed({ children }: { children: string }) {
  return (
    <>
      {letters(children).map((c, i) =>
        c === STACK ? (
          <span key={i} className="whitespace-nowrap">
            {/* Set from Noto Sans's own measures: the dot under the foot of the tick, with a gap that shows. */}
            <i className="relative -top-[0.07em]">'</i>
            <span className="-ml-[0.2em]">·</span>
          </span>
        ) : c === "'" ? (
          <i key={i}>'</i>
        ) : (
          <Fragment key={i}>{c}</Fragment>
        )
      )}
    </>
  );
}
