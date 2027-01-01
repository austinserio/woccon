import { ReactNode, useEffect, useRef } from "react";
import { StepTip } from "./StepTip";
import { Water } from "./Water";

export function PageHeader({
  title,
  subtitle,
  action,
}: {
  title: string;
  subtitle?: string;
  action?: ReactNode;
}) {
  return (
    <div className="mb-7 flex flex-wrap items-start justify-between gap-4">
      <div className="min-w-0">
        <h1 className="page-title">{title}</h1>
        {subtitle && <p className="page-subtitle">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string; hover?: boolean }) {
  return <div className={`panel-card ${className}`}>{children}</div>;
}

export interface Option<T extends string> {
  id: T;
  label: string;
  /** Shown as a small number after the label. */
  count?: number;
  /** Shown instead of the number where there is room. */
  countLabel?: string;
}

function Count({ option }: { option: Option<string> }) {
  if (option.count === undefined) return null;
  const n = option.count.toLocaleString();
  if (!option.countLabel) return <span className="count-pill">{n}</span>;
  return (
    <span className="count-pill">
      <span className="sm:hidden">{n}</span>
      <span className="hidden sm:inline">{option.countLabel}</span>
    </span>
  );
}

/** The views of one page. */
export function TabStrip<T extends string>({
  options,
  value,
  onChange,
}: {
  options: Option<T>[];
  value: T;
  onChange: (v: T) => void;
}) {
  const strip = useRef<HTMLDivElement>(null);
  // On a phone the open tab may be off the side.
  useEffect(() => {
    const box = strip.current;
    const tab = box?.querySelector<HTMLElement>('[aria-pressed="true"]');
    if (box && tab) box.scrollLeft = tab.offsetLeft - box.offsetLeft - (box.clientWidth - tab.offsetWidth) / 2;
  }, [value]);
  return (
    <div ref={strip} className="tab-strip">
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          aria-pressed={value === o.id}
          onClick={() => onChange(o.id)}
          className={`tab-link ${value === o.id ? "tab-link-active" : ""}`}
        >
          {o.label}
          <Count option={o} />
        </button>
      ))}
    </div>
  );
}

/** Filters and choices inside a view. */
export function PillTabs<T extends string>({
  options,
  value,
  onChange,
}: {
  options: Option<T>[];
  value: T;
  onChange: (v: T) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          aria-pressed={value === o.id}
          onClick={() => onChange(o.id)}
          className={`pill-tab ${value === o.id ? "pill-tab-active" : "pill-tab-inactive"}`}
        >
          {o.label}
          <Count option={o} />
        </button>
      ))}
    </div>
  );
}

export function Pager({
  page,
  pageSize,
  total,
  onChange,
}: {
  page: number;
  pageSize: number;
  total: number;
  onChange: (page: number) => void;
}) {
  if (total <= pageSize) return null;
  const go = (p: number) => {
    onChange(p);
    window.scrollTo({ top: 0 });
  };
  return (
    <div className="mt-6 flex items-center justify-between gap-3">
      <button type="button" disabled={page <= 1} onClick={() => go(page - 1)} className="btn-secondary">
        Previous
      </button>
      <span className="text-sm text-render-muted">
        Page {page} of {Math.ceil(total / pageSize).toLocaleString()}
      </span>
      <button type="button" disabled={page * pageSize >= total} onClick={() => go(page + 1)} className="btn-secondary">
        Next
      </button>
    </div>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <span className="inline-flex items-center gap-2 text-sm text-render-muted" role="status">
      <span className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-white/20 border-t-white" />
      {label}
    </span>
  );
}

export function EmptyState({ message, title }: { message: string; title?: string }) {
  return (
    <div className="py-12 text-center text-sm text-render-muted">
      {title && <p className="mb-1 font-display text-base text-render-text">{title}</p>}
      <p>{message}</p>
    </div>
  );
}

/** The panel a page opens on: what this is, how many, and whatever finds things in it. */
export function Hero({
  title,
  count,
  about,
  tip,
  level,
  children,
}: {
  title: string;
  count?: number;
  /** What this step does for the language, behind an (i). */
  tip?: string;
  about?: ReactNode;
  level?: number;
  children?: ReactNode;
}) {
  return (
    <div className="hero mb-7">
      <Water level={level} />
      <h2 className="flex flex-wrap items-center gap-2.5 font-display text-2xl font-medium tracking-tight">
        {title}
        {count !== undefined && <span className="count-pill">{count.toLocaleString()}</span>}
        {tip && <StepTip step={title}>{tip}</StepTip>}
      </h2>
      {about && <p className="mt-1.5 max-w-2xl text-[15px] leading-relaxed text-render-muted">{about}</p>}
      {children}
    </div>
  );
}
