import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api, clearToken, getToken, User } from "../api";
import { useEffect, useState } from "react";
import { Spinner } from "./ui";
import { PhoneMenuWater } from "./Water";
import { AuthProvider } from "../context/AuthContext";
import { Counts, ReviewCountsProvider, useReviewCounts } from "../context/ReviewCounts";
import { isAdmin, canReview, canWrite, ROLE_LABELS, normalizeRole } from "../utils/roles";

const publicNav = [
  { to: "/rules", label: "Grammar rules", waiting: ["rules", "catawba_grammar"] },
  { to: "/dictionary", label: "Dictionary", waiting: ["lexicon", "catawba"] },
  { to: "/comparative", label: "Comparative", waiting: ["links"] },
  { to: "/chat", label: "Chat", waiting: [] },
  { to: "/credits", label: "Credits", waiting: [] },
] satisfies { to: string; label: string; waiting: (keyof Counts)[] }[];

const authNav = [
  { to: "/reconstruction", label: "Reconstruction", minAccess: "member" as const, waiting: ["pieces", "suggested"] as (keyof Counts)[] },
  { to: "/upload", label: "Upload", minAccess: "worker" as const },
  { to: "/library", label: "Library", minAccess: "member" as const },
  { to: "/audit", label: "Audit log", minAccess: "admin" as const },
  { to: "/users", label: "Team", minAccess: "admin" as const },
];

const COUNT_NAMES: Record<keyof Counts, string> = {
  pieces: "word parts",
  suggested: "suggested words",
  rules: "Woccon rules",
  catawba_grammar: "Catawba grammar notes",
  lexicon: "Woccon words",
  catawba: "Catawba words",
  links: "links",
};

function NavItem({ to, label, waiting = [] }: { to: string; label: string; waiting?: (keyof Counts)[] }) {
  const { counts } = useReviewCounts();
  const n = waiting.reduce((sum, k) => sum + (counts[k] ?? 0), 0);
  const what = waiting
    .filter((k) => counts[k])
    .map((k) => `${counts[k]?.toLocaleString()} ${COUNT_NAMES[k]}`)
    .join(", ");
  return (
    <NavLink to={to} className={({ isActive }) => `nav-link ${isActive ? "nav-link-active" : ""}`}>
      <span className="nav-label">{label}</span>
      {n > 0 && (
        <span className="count-pill" title={`Waiting for review: ${what}`}>
          {n.toLocaleString()}
        </span>
      )}
    </NavLink>
  );
}

function canSeeNav(item: { minAccess: string }, role: string) {
  if (item.minAccess === "admin") return isAdmin(role);
  if (item.minAccess === "linguist") return canReview(role);
  if (item.minAccess === "worker") return canWrite(role);
  return true;
}

export default function Layout() {
  const [user, setUser] = useState<User | null>(null);
  // Until we know who is signed in, admin pages would send everyone away.
  const [known, setKnown] = useState(!getToken());
  const navigate = useNavigate();

  useEffect(() => {
    api<User | null>("/auth/me")
      .then((u) => setUser(u))
      .catch(() => setUser(null))
      .finally(() => setKnown(true));
  }, []);

  const logout = () => {
    clearToken();
    navigate("/login");
  };

  const role = user ? normalizeRole(user.role) : "member";

  const [menuOpen, setMenuOpen] = useState(false);
  const { key, pathname } = useLocation();
  const overWater = pathname === "/chat"; // the page with <PageWater />, which runs on under the side menu
  useEffect(() => setMenuOpen(false), [key]);
  useEffect(() => {
    if (!menuOpen) return;
    document.body.style.overflow = "hidden";
    const close = (e: KeyboardEvent) => e.key === "Escape" && setMenuOpen(false);
    window.addEventListener("keydown", close);
    return () => {
      document.body.style.overflow = "";
      window.removeEventListener("keydown", close);
    };
  }, [menuOpen]);

  const nav = (
    <>
      {publicNav.map((item) => (
        <NavItem key={item.to} {...item} />
      ))}
      {user && authNav.filter((item) => canSeeNav(item, user.role)).map((item) => <NavItem key={item.to} {...item} />)}
    </>
  );
  const account = user ? (
    <>
      <p className="truncate text-sm text-render-text" title={user.email}>
        {user.display_name || user.email}
      </p>
      <p className="mt-0.5 text-xs text-render-subtle">{ROLE_LABELS[role] || role}</p>
      <button type="button" onClick={logout} className="btn-text mt-2">
        Log out
      </button>
    </>
  ) : (
    <button type="button" onClick={() => navigate("/login")} className="btn-secondary">
      Sign in
    </button>
  );
  const privacy = (
    <Link to="/privacy" className="mt-3 block text-xs text-render-muted hover:text-white">
      Privacy
    </Link>
  );
  const wordmark = (
    <Link to="/" className="flex items-center gap-2.5">
      <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-render-accent font-display text-sm font-semibold text-water-ink">
        W
      </span>
      <span className="font-display text-[17px] font-medium tracking-tight text-render-text">Woccon</span>
    </Link>
  );

  return (
    <AuthProvider user={user}>
      <ReviewCountsProvider user={user}>
        <div className="min-h-screen bg-render-canvas lg:flex">
          {/* Phones and tablets: a plain bar; its open menu is glass over the wave */}
          <PhoneMenuWater open={menuOpen} />
          <header className="over-water sticky top-0 z-30 flex h-14 items-center justify-between px-5 lg:hidden">
            {wordmark}
            <button
              type="button"
              aria-expanded={menuOpen}
              aria-controls="phone-menu"
              onClick={() => setMenuOpen(!menuOpen)}
              className="btn-secondary"
            >
              {menuOpen ? "Close" : "Menu"}
            </button>
          </header>
          {menuOpen && (
            <div
              id="phone-menu"
              className="phone-menu over-water fixed inset-x-0 bottom-0 top-14 z-30 flex flex-col overflow-y-auto px-5 pb-[max(1.5rem,env(safe-area-inset-bottom))] pt-4 text-center lg:hidden"
            >
              <nav className="phone-nav my-auto flex flex-col">{nav}</nav>
              <div className="mt-6 shrink-0 border-t border-white/[0.08] pt-5">{account}{privacy}</div>
            </div>
          )}

          <aside className={`sticky top-0 z-10 hidden h-screen w-60 shrink-0 flex-col self-start border-r px-5 py-7 lg:flex ${overWater ? "glass-nav" : "border-white/[0.07]"}`}>
            <div className="mb-8">{wordmark}</div>
            <nav className="flex min-h-0 flex-1 flex-col gap-0.5 overflow-y-auto">{nav}</nav>
            <div className="mt-6 shrink-0 border-t border-white/[0.08] pt-4">{account}{privacy}</div>
          </aside>

          <main className="min-w-0 flex-1">
            <div className="mx-auto max-w-5xl px-5 py-7 lg:px-10 lg:py-12">
              {known ? <Outlet /> : <Spinner label="Loading…" />}
            </div>
          </main>
        </div>
      </ReviewCountsProvider>
    </AuthProvider>
  );
}
