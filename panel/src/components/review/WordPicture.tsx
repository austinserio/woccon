import { useEffect } from "react";
import { Context, useSourceImage } from "../../utils/useSourceImage";

/** The printed word in its blue box, or the lines around it. */
export function WordPicture({
  id,
  context,
  className,
  onReady,
}: {
  id: string;
  context: Context;
  className: string;
  onReady?: (ok: boolean) => void;
}) {
  const { url, error, loading } = useSourceImage(id, context);
  useEffect(() => {
    if (error) onReady?.(false);
  }, [error]);
  return (
    <div className={`flex items-center justify-center overflow-hidden rounded-xl bg-white ${className}`}>
      {url && !error && (
        <img
          src={url}
          alt="The word as printed, in a blue box"
          onLoad={() => onReady?.(true)}
          className={`max-h-full w-full object-contain ${loading ? "opacity-50" : ""}`}
        />
      )}
      {!url && !error && <span className="text-xs text-neutral-500">Loading picture…</span>}
      {error && <span className="px-3 text-center text-xs text-red-700">{error}</span>}
    </div>
  );
}
