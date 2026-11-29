import type { Bucket } from "@/types/contracts";

const BUCKET_STYLE: Record<Bucket, string> = {
  strong: "bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200",
  possible: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-200",
  low: "bg-stone-200 text-stone-700 dark:bg-stone-800 dark:text-stone-300",
  excluded: "bg-rose-100 text-rose-900 dark:bg-rose-950 dark:text-rose-200",
};

export function BucketBadge({ bucket }: { bucket: Bucket | null }) {
  if (!bucket) {
    return <span className="rounded px-2 py-0.5 text-xs font-medium bg-stone-200 text-stone-700 dark:bg-stone-800 dark:text-stone-300">Unscored</span>;
  }
  return (
    <span className={`rounded px-2 py-0.5 text-xs font-medium capitalize ${BUCKET_STYLE[bucket]}`}>
      {bucket}
    </span>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <span role="status" className="inline-flex items-center gap-2 text-sm text-stone-600 dark:text-stone-400">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-stone-300 border-t-amber-600 dark:border-stone-700 dark:border-t-amber-400" />
      {label ?? "Loading"}
    </span>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-md border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900 dark:border-rose-900 dark:bg-rose-950 dark:text-rose-200">
      <p>{message}</p>
      {onRetry && (
        <button onClick={onRetry} className="mt-2 font-medium underline">Try again</button>
      )}
    </div>
  );
}

export function scoreText(total: number | null): string {
  return total === null ? "Not scored" : String(total);
}
