import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { api, User } from "../api";
import { canReview } from "../utils/roles";

/** What is waiting for review in each area. Linguists are only told about word parts and suggested words. */
export interface Counts {
  pieces?: number;
  suggested?: number;
  rules?: number;
  catawba_grammar?: number;
  lexicon?: number;
  catawba?: number;
  links?: number;
}

const Context = createContext<{ counts: Counts; refresh: () => void }>({ counts: {}, refresh: () => {} });

export function ReviewCountsProvider({ user, children }: { user: User | null; children: ReactNode }) {
  const [counts, setCounts] = useState<Counts>({});
  const { pathname } = useLocation();
  const allowed = user ? canReview(user.role) : false;

  const refresh = useCallback(() => {
    if (!allowed) {
      setCounts({});
      return;
    }
    api<Counts>("/word-review/counts")
      .then(setCounts)
      .catch(() => {});
  }, [allowed]);

  useEffect(refresh, [refresh, pathname]);

  const value = useMemo(() => ({ counts, refresh }), [counts, refresh]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useReviewCounts() {
  return useContext(Context);
}
