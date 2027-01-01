import { type ReactNode, useEffect, useRef } from "react";

/**
 * The moving water from the MMIP review panel (its `reviewWaterSurfaceY` and `reviewWater` tokens), along the foot of a
 * `.hero` panel. The cycle lengths, wave shape and easing are that panel's; the height and colours are fitted to the strip.
 */
const FAST_CYCLE_S = 5;
const SLOW_CYCLE_S = 24;
const BACK = { timeScale: 0.92, timeOffset: 0.8, ampScale: 0.75 };
const EASE_PER_FRAME = 0.025;

/**
 * Sizes in px. `rest` is the water's height and `swell` how far it moves, each at `level` 0 and 1; `wave` is the length of one
 * wave. Crests reach a little over twice `swell` above the water line, so fuller water is calmer: that keeps it inside the
 * 80px `.hero` leaves free under its text.
 */
const PHONE = { rest: [28, 52], swell: [9, 9], wave: 700 };
const WIDE = { rest: [40, 58], swell: [17, 9], wave: 1100 };

function surfaceY(x: number, t: number, rest: number, amp: number, waveWidth: number) {
  const u = (x / waveWidth) * Math.PI * 2;
  const a1 = t * ((Math.PI * 2) / FAST_CYCLE_S);
  const a2 = t * ((Math.PI * 2) / SLOW_CYCLE_S);
  return (
    rest +
    Math.sin(u + a1) * amp +
    Math.sin(u * 2.15 - a1 * 1.15) * amp * 0.55 +
    Math.sin(u * 0.55 + a2) * amp * 0.4 +
    Math.sin(u * 3.1 + a2 * 0.85) * amp * 0.22 +
    Math.cos(a1 * 0.5) * amp * 0.12
  );
}

/** One picture of the water: the canvas in px, seconds since it began (0 when still), and the level it has reached. */
type Draw = (ctx: CanvasRenderingContext2D, w: number, h: number, t: number, level: number) => void;

/** Keeps `draw` going on a canvas while it can be seen, easing toward `level`. Still for anyone who asks their device for less motion. */
function useWater(level: number, draw: Draw) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const target = useRef(level);
  const wake = useRef(() => {});

  useEffect(() => {
    target.current = level;
    wake.current();
  }, [level]);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const lessMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let current = target.current;
    let onScreen = true;
    let raf = 0;

    const paint = (now: number) => {
      const w = canvas.clientWidth;
      const h = canvas.clientHeight;
      if (!w || !h) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      if (canvas.width !== Math.floor(w * dpr) || canvas.height !== Math.floor(h * dpr)) {
        canvas.width = Math.floor(w * dpr);
        canvas.height = Math.floor(h * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      current += (target.current - current) * (lessMotion.matches ? 1 : EASE_PER_FRAME);
      draw(ctx, w, h, lessMotion.matches ? 0 : now / 1000, current);
    };

    const loop = (now: number) => {
      paint(now);
      raf = onScreen && !lessMotion.matches ? requestAnimationFrame(loop) : 0;
    };
    // Draws at once, then keeps going only while it can be seen and motion is welcome.
    const start = () => {
      cancelAnimationFrame(raf);
      loop(performance.now());
    };
    wake.current = start;
    start();

    const resized = new ResizeObserver(start);
    resized.observe(canvas);
    const seen = new IntersectionObserver(([entry]) => {
      onScreen = entry.isIntersecting;
      start();
    });
    seen.observe(canvas);
    lessMotion.addEventListener("change", start);
    return () => {
      cancelAnimationFrame(raf);
      resized.disconnect();
      seen.disconnect();
      lessMotion.removeEventListener("change", start);
      wake.current = () => {};
    };
  }, [draw]);

  return canvasRef;
}

/** The surface as a path, sampled every `step` px. */
function surface(ctx: CanvasRenderingContext2D, w: number, step: number, y: (x: number) => number) {
  ctx.beginPath();
  for (let x = 0; x <= w + step; x += step) ctx.lineTo(x, y(x));
}

function fillBelow(ctx: CanvasRenderingContext2D, w: number, h: number) {
  ctx.lineTo(w + 8, h);
  ctx.lineTo(0, h);
  ctx.closePath();
  ctx.fill();
}

const drawStrip: Draw = (ctx, w, h, t, level) => {
  const size = w < 640 ? PHONE : WIDE;
  const at = ([low, high]: number[]) => low + (high - low) * level;
  const line = h - at(size.rest);
  const swell = at(size.swell);
  const wave = (time: number, rest: number, a: number) => {
    surface(ctx, w, 4, (x) => surfaceY(x, time, rest, a, size.wave));
    fillBelow(ctx, w, h);
  };

  ctx.globalAlpha = 0.4;
  ctx.fillStyle = "#1f7fae";
  wave(t * BACK.timeScale + BACK.timeOffset, line - swell * 0.7, swell * BACK.ampScale);

  // The colour starts at the highest crest of the moment, so there is always a bright one.
  let crest = h;
  for (let x = 0; x <= w; x += 8) crest = Math.min(crest, surfaceY(x, t, line, swell, size.wave));
  const water = ctx.createLinearGradient(0, crest, 0, h);
  water.addColorStop(0, "#7bedd8");
  water.addColorStop(0.22, "#3fbfa7");
  water.addColorStop(0.55, "#1f7fae");
  water.addColorStop(1, "#0b2f57");
  ctx.globalAlpha = 0.85;
  ctx.fillStyle = water;
  wave(t, line, swell);
};

/** `level` (0 to 1) raises the water, so it can show progress. */
export function Water({ level = 0 }: { level?: number }) {
  return <canvas ref={useWater(level, drawStrip)} aria-hidden className="absolute inset-x-0 bottom-0 -z-10 block h-20 w-full" />;
}

/**
 * The whole-page water, with the review panel's own numbers (its `reviewWater` tokens, "full" and "mobile" strength).
 * There the sky is black, so its darkening layer only shows on the water. Ours isn't, so it goes on the water alone.
 */
const PAGE = {
  stops: [[0, "#7bedd8"], [0.22, "#3fbfa7"], [0.55, "#1f7fae"], [1, "#0b2f57"]] as const,
  back: "rgba(11, 47, 87, 0.4)",
  backDrop: 0.08,
  crest: "rgba(200, 255, 244, 0.35)",
  shade: 0.24,
  wide: { amp: 0.07, ampMax: 60, wave: 1500 },
  phone: { amp: 0.05, ampMax: 40, wave: 700 },
  /** Below 1024px there is a 56px bar along the top. Open, its menu is glass and the waterline rests behind the bar. Closed, the bar is plain, so a page's water starts under it. */
  menuLine: 44,
  underBarLine: 124,
  /** Sign-in: wide waves on every screen, half full, darkened twice (once with the water, once by the page). */
  signIn: { level: 0.5, shade: 1 - 0.76 * 0.76 },
};

const drawPage =
  (where: "page" | "menu" | "signIn"): Draw =>
  (ctx, w, _, t, level) => {
    const signIn = where === "signIn";
    const h = window.innerHeight; // always the whole window's water, whatever part of it the canvas shows
    const size = window.innerWidth <= 640 && !signIn ? PAGE.phone : PAGE.wide;
    const amp = Math.min(size.amp * h, size.ampMax);
    const top = window.innerWidth < 1024 && !signIn ? (where === "menu" ? PAGE.menuLine : PAGE.underBarLine) : h * (1 - level);
    const step = Math.max(2, Math.floor(w / 220));
    const front = (x: number) => surfaceY(x, t, top, amp, size.wave);

    const water = ctx.createLinearGradient(0, top - amp * 1.2, w * 0.85, h);
    for (const [stop, color] of PAGE.stops) water.addColorStop(stop, color);
    ctx.fillStyle = water;
    surface(ctx, w, step, front);
    fillBelow(ctx, w, h);

    ctx.fillStyle = PAGE.back;
    surface(ctx, w, step, (x) => surfaceY(x, t * BACK.timeScale + BACK.timeOffset, top + h * PAGE.backDrop, amp * BACK.ampScale, size.wave));
    fillBelow(ctx, w, h);

    ctx.strokeStyle = PAGE.crest;
    ctx.lineWidth = 2;
    surface(ctx, w, step, front);
    ctx.stroke();

    ctx.globalCompositeOperation = "source-atop";
    ctx.fillStyle = `rgba(0, 0, 0, ${signIn ? PAGE.signIn.shade : PAGE.shade})`;
    ctx.fillRect(0, 0, w, h);
    ctx.globalCompositeOperation = "source-over";
  };

const drawMain = drawPage("page");
const drawMenu = drawPage("menu");
const drawSignIn = drawPage("signIn");

/**
 * Behind the phone bar and its menu. Closed, the bar is plain and has no edge: it fades into the page. Open, the same water runs under the
 * bar and the menu, with one sheet of glass over both. Solid behind, so the page's own words never show through.
 */
export function PhoneMenuWater({ open }: { open: boolean }) {
  return (
    <div aria-hidden className={`phone-water ${open ? "h-full" : "phone-water-bar"}`}>
      {open && <MenuWater />}
    </div>
  );
}

function MenuWater() {
  return (
    <>
      <canvas ref={useWater(0, drawMenu)} className="block h-full w-full" />
      <div className="glass-nav absolute inset-0" />
    </>
  );
}

const WHOLE_PAGE = "pointer-events-none fixed inset-0 block h-full w-full";

/** Water behind a whole page, side menu included. `level` is the share of the window it fills beside the side menu; on a phone it fills all of it below the bar. Text goes on glass, never on it. */
export function PageWater({ level }: { level: number }) {
  return <canvas ref={useWater(level, drawMain)} aria-hidden className={WHOLE_PAGE} />;
}

/** The sign-in screens: water over the whole window, and the form on a glass card in the middle. */
export function SignInPage({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-render-canvas p-6">
      <canvas ref={useWater(PAGE.signIn.level, drawSignIn)} aria-hidden className={WHOLE_PAGE} />
      {children}
    </div>
  );
}
