import { KeyboardEvent, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

const GAP = 8;
const EDGE = 16;

/**
 * An (i) beside a step's name, with what the step does for the language on frosted glass (`.glass-tip`).
 * Opens on hover, on keyboard focus, and on a tap or click, which keeps it open until a second tap, Escape or a tap elsewhere.
 * Drawn on the page itself, because the panel it sits in clips what hangs out of it.
 */
export function StepTip({ step, children }: { step: string; children: string }) {
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const tip = useRef<HTMLParagraphElement>(null);
  const leaving = useRef(0);
  const [open, setOpen] = useState(false);
  const [kept, setKept] = useState(false);
  const [at, setAt] = useState<{ left: number; top: number }>();

  const show = () => {
    window.clearTimeout(leaving.current);
    setOpen(true);
  };
  const hide = () => {
    window.clearTimeout(leaving.current);
    setOpen(false);
    setKept(false);
  };
  const leave = () => {
    if (!kept) leaving.current = window.setTimeout(hide, 150); // long enough to move onto the tip and read it
  };

  useLayoutEffect(() => {
    if (!open || !button.current || !tip.current) return setAt(undefined);
    const b = button.current.getBoundingClientRect();
    const t = tip.current.getBoundingClientRect();
    const width = document.documentElement.clientWidth;
    const below = b.bottom + GAP + t.height <= window.innerHeight || b.top - GAP - t.height < 0;
    setAt({
      left: Math.max(EDGE, Math.min(b.left + b.width / 2 - t.width / 2, width - EDGE - t.width)) + window.scrollX,
      top: (below ? b.bottom + GAP : b.top - GAP - t.height) + window.scrollY,
    });
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const elsewhere = (e: PointerEvent) => {
      if (!button.current?.contains(e.target as Node) && !tip.current?.contains(e.target as Node)) hide();
    };
    document.addEventListener("pointerdown", elsewhere);
    window.addEventListener("resize", hide);
    return () => {
      document.removeEventListener("pointerdown", elsewhere);
      window.removeEventListener("resize", hide);
    };
  }, [open]);
  useEffect(() => () => window.clearTimeout(leaving.current), []);

  return (
    <>
      <button
        ref={button}
        type="button"
        aria-label={`What this does: ${step}`}
        aria-expanded={open}
        aria-describedby={open ? id : undefined}
        onPointerEnter={(e) => e.pointerType === "mouse" && show()}
        onPointerLeave={(e) => e.pointerType === "mouse" && leave()}
        onFocus={(e) => e.currentTarget.matches(":focus-visible") && show()}
        onBlur={hide}
        onClick={() => {
          if (kept) return hide();
          show();
          setKept(true);
        }}
        onKeyDown={(e: KeyboardEvent) => e.key === "Escape" && hide()}
        className="group -my-3 -ml-1 inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-full align-middle"
      >
        <span
          aria-hidden
          className="flex h-[18px] w-[18px] items-center justify-center rounded-full border border-current font-sans text-xs font-semibold leading-none text-water-teal transition-colors group-hover:text-water-mint"
        >
          i
        </span>
      </button>
      {open &&
        createPortal(
          <p
            ref={tip}
            id={id}
            role="tooltip"
            className="glass-tip"
            style={at ?? { left: 0, top: 0, visibility: "hidden" }}
            onPointerEnter={show}
            onPointerLeave={(e) => e.pointerType === "mouse" && leave()}
          >
            {children}
          </p>,
          document.body
        )}
    </>
  );
}
