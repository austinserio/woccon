import { useEffect, useState } from "react";
import { getToken } from "../api";

/** How much of the page to show: the word alone, the word among its neighbours (0), up to the whole page (3). */
export type Context = "tight" | number;

/** The picture of the print a Catawba entry was read from. */
export function useSourceImage(rowId: string, context: Context, enabled = true) {
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!enabled) return;
    let objectUrl: string | null = null;
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchSourceImage(rowId, context)
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch((e: Error) => !cancelled && setError(e.message))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [enabled, context, rowId]);

  return { url, error, loading };
}

/** Also used on its own to have the next word's picture ready: the browser keeps it. */
export async function fetchSourceImage(rowId: string, context: Context) {
  const token = getToken();
  const res = await fetch(`/api/pending/catawba/${rowId}/source-image?${context === "tight" ? "tight=true" : `context=${context}`}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body?.detail || `Image unavailable (${res.status})`);
  }
  return res.blob();
}
