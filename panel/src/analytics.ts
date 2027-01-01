/**
 * Google Analytics (GA4). Off unless the server has GA_MEASUREMENT_ID set.
 *
 * Pages are reported by path. Query strings are dropped, and the invite and password reset pages
 * are never reported, because their addresses carry one-time tokens. Clicks and searches are
 * reported on the public pages only, and not while they are showing "To review", so unpublished
 * review material is never sent.
 *
 * What is collected here must match the Privacy page (pages/Privacy.tsx).
 */
import { useEffect, useRef } from "react";
import { useLocation } from "react-router-dom";
import { api } from "./api";

declare global {
  interface Window {
    dataLayer?: unknown[];
  }
}

const PRIVATE_PAGES = /\/(accept-invite|reset-password)(\/|$)/;
const CLICK_PAGES = /^\/panel\/(rules|dictionary|comparative)\/?$/;

/** Review sits inside the public pages, marked by ?review=1 (components/review/ReviewSwitch.tsx). */
function reportsClicks() {
  const { pathname, search } = window.location;
  return started && CLICK_PAGES.test(pathname) && !new URLSearchParams(search).has("review");
}

const PAGE_TITLES: Record<string, string> = {
  "/rules": "Grammar rules",
  "/dictionary": "Dictionary",
  "/comparative": "Comparative",
  "/chat": "Chat",
  "/credits": "Credits",
  "/privacy": "Privacy",
  "/login": "Sign in",
  "/forgot-password": "Forgot password",
  "/reconstruction": "Reconstruction",
  "/upload": "Upload",
  "/library": "Library",
  "/audit": "Audit log",
  "/users": "Team",
};

let measurementId: Promise<string | null> | null = null;
let started = false;
let lastReported: string | null = null;

function gtag(..._args: unknown[]) {
  // Google's tag reads the raw `arguments` object; it ignores plain arrays.
  window.dataLayer!.push(arguments);
}

function getMeasurementId() {
  measurementId ??= api<{ ga_measurement_id: string | null }>("/site-config")
    .then((config) => config.ga_measurement_id)
    .catch(() => null);
  return measurementId;
}

function withoutQuery(url: string) {
  return url.split(/[?#]/)[0];
}

function start(id: string) {
  started = true;
  // Google checks this switch before each send. Reading the address live also covers someone
  // pressing Back onto an invite or reset link.
  Object.defineProperty(window, `ga-disable-${id}`, {
    get: () => PRIVATE_PAGES.test(window.location.pathname),
  });
  window.dataLayer = window.dataLayer || [];
  // These must come before "js": that command makes Google's tag set itself up and count the page,
  // query string included, and settings sent after it are too late to stop that.
  gtag("set", {
    page_location: withoutQuery(window.location.href),
    page_referrer: PRIVATE_PAGES.test(document.referrer) ? "" : withoutQuery(document.referrer),
    send_page_view: false,
    allow_google_signals: false,
    allow_ad_personalization_signals: false,
  });
  gtag("js", new Date());
  gtag("config", id, { send_page_view: false });
  const script = document.createElement("script");
  script.async = true;
  script.src = `https://www.googletagmanager.com/gtag/js?id=${id}`;
  document.head.appendChild(script);
}

/** Reports a page view each time the path changes. */
export function usePageViews() {
  const { pathname } = useLocation();

  useEffect(() => {
    // "/" only redirects to the rules page.
    if (pathname === "/" || PRIVATE_PAGES.test(pathname)) return;
    let cancelled = false;
    getMeasurementId().then((id) => {
      if (!id || cancelled || pathname === lastReported) return;
      lastReported = pathname;
      if (!started) start(id);
      const page = {
        page_location: withoutQuery(window.location.href),
        page_title: PAGE_TITLES[pathname.replace(/\/$/, "")] ?? "Other",
      };
      gtag("set", page);
      gtag("event", "page_view", page);
    });
    return () => {
      cancelled = true;
    };
  }, [pathname]);
}

type ClickEvent =
  | "open_entry"
  | "play_audio"
  | "view_source"
  | "view_printed_word"
  | "open_document"
  | "change_view"
  | "apply_filter";

/**
 * Reports a click. `type` says what kind of thing it was and `id` which one; Google Analytics
 * shows them as its built-in "Content type" and "Content ID".
 */
export function track(event: ClickEvent, type: string, id: string) {
  if (!reportsClicks()) return;
  gtag("event", event, { content_type: type, content_id: id.slice(0, 100) });
}

/**
 * Reports a search once the visitor stops typing and the results are in. Anything that could be an
 * email address or a phone number is left out.
 */
export function useTrackSearch(area: string, term: string, ready: boolean, results: number) {
  const lastSent = useRef("");
  const search = term.trim().toLowerCase();

  useEffect(() => {
    if (!search) lastSent.current = "";
    if (search.length < 2 || !ready) return;
    const timer = window.setTimeout(() => {
      const key = `${area}:${search}`;
      if (key === lastSent.current || search.length > 60 || /[@\d]/.test(search)) return;
      if (!reportsClicks()) return;
      lastSent.current = key;
      const details = { search_term: search, content_type: area };
      gtag("event", "search", details);
      if (results === 0) gtag("event", "search_no_results", details);
    }, 1500);
    return () => window.clearTimeout(timer);
  }, [area, search, ready, results]);
}
