import { humanize } from "@/lib/format";
import type { FilterOutcome, FilterResult, HardFilterResult } from "@/types/contracts";

const OUTCOME_STYLE: Record<FilterOutcome, string> = {
  pass: "bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200",
  fail: "bg-rose-100 text-rose-900 dark:bg-rose-950 dark:text-rose-200",
  unknown: "bg-stone-200 text-stone-700 dark:bg-stone-800 dark:text-stone-300",
};

export default function FilterList({
  results, overall,
}: {
  results: FilterResult[];
  overall: HardFilterResult | null;
}) {
  return (
    <div className="space-y-3">
      <p className="text-sm">
        Overall result: <span className="font-medium">{overall ? humanize(overall) : "Not checked yet"}</span>
      </p>
      {results.length === 0 && (
        <p className="text-sm text-stone-600 dark:text-stone-400">No filter results yet.</p>
      )}
      <ul className="divide-y divide-stone-200 dark:divide-stone-800">
        {results.map((r, i) => (
          <li key={`${r.filter_name}-${i}`} className="py-2 text-sm">
            <div className="flex items-center gap-2">
              <span className="font-medium">{humanize(r.filter_name)}</span>
              <span className={`rounded px-2 py-0.5 text-xs font-medium ${OUTCOME_STYLE[r.outcome]}`}>
                {humanize(r.outcome) === "Unknown" ? "Unknown" : r.outcome}
              </span>
            </div>
            <p className="mt-1 text-stone-700 dark:text-stone-300">{r.reason}</p>
            {r.evidence.length > 0 && (
              <ul className="mt-1 space-y-1 border-l-2 border-stone-300 pl-3 text-stone-600 dark:border-stone-700 dark:text-stone-400">
                {r.evidence.map((e, j) => <li key={j}>{e}</li>)}
              </ul>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
