import { useEffect, useRef, useState } from "react";
import { SourceImageLocation } from "../api";
import { useSourceImage } from "../utils/useSourceImage";

const WORD_LABELS = ["Word", "Lines around", "More", "Whole page"];
const STRIP_LABELS = ["Strip", "More", "Most", "Whole page"];

/**
 * The print a Catawba entry was read from, cut from the source PDF by the API. Opens zoomed in on
 * the word, outlined in blue; the buttons step back to the lines around it and the whole page.
 * Loads only when scrolled into view (review lists are long).
 */
export function SourceStrip({ rowId, location }: { rowId: string; location: SourceImageLocation }) {
  const holder = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(false);
  const zoomable = location.word != null || location.strip != null;
  const labels = location.word != null ? WORD_LABELS : STRIP_LABELS;
  const [context, setContext] = useState(zoomable ? 0 : 3);
  const { url, error, loading } = useSourceImage(rowId, context, visible);

  useEffect(() => {
    const el = holder.current;
    if (!el) return;
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setVisible(true);
          obs.disconnect();
        }
      },
      { rootMargin: "300px" }
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  const where =
    location.strip == null || location.word != null
      ? `PDF page ${location.page}`
      : `page ${location.page}, strip ${location.strip + 1}${location.line != null ? `, line ${location.line + 1}` : ""}`;

  return (
    <div ref={holder} className="mt-3">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <span className="eyebrow">Printed source · {where}</span>
        {zoomable && (
          <div className="flex flex-wrap gap-1">
            {labels.map((label, i) => (
              <button
                key={label}
                type="button"
                onClick={() => setContext(i)}
                aria-pressed={context === i}
                className={`rounded-full px-3 py-1 font-display text-xs transition-colors [@media(pointer:coarse)]:min-h-[40px] ${
                  context === i
                    ? "bg-white font-medium text-black"
                    : "text-render-muted hover:text-white"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        )}
      </div>
      <div className="rounded-xl overflow-hidden border border-render-border bg-white min-h-[48px] flex items-center justify-center">
        {url && !error && (
          <img src={url} alt={`Source image, ${where}`} className={`w-full h-auto ${loading ? "opacity-60" : ""}`} />
        )}
        {!url && loading && <span className="text-xs text-neutral-500 py-4">Loading page image…</span>}
        {error && <span className="text-xs text-red-600 py-4 px-3">{error}</span>}
      </div>
    </div>
  );
}
