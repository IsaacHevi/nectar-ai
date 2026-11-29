"use client";
import { humanize } from "@/lib/format";
import { OPPORTUNITY_STATUSES, type OpportunityStatus } from "@/types/contracts";

export type SaveState = "idle" | "saving" | "saved" | "error";

export default function StatusSelect({
  value, onChange, state, error,
}: {
  value: OpportunityStatus;
  onChange: (s: OpportunityStatus) => void;
  state: SaveState;
  error?: string | null;
}) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      <label htmlFor="status-select" className="text-sm font-medium">Status</label>
      <select
        id="status-select"
        value={value}
        disabled={state === "saving"}
        onChange={(e) => onChange(e.target.value as OpportunityStatus)}
        className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm dark:border-stone-700 dark:bg-stone-900"
      >
        {OPPORTUNITY_STATUSES.map((s) => (
          <option key={s} value={s}>{humanize(s)}</option>
        ))}
      </select>
      <span aria-live="polite" className="text-sm">
        {state === "saving" && <span className="text-stone-600 dark:text-stone-400">Saving</span>}
        {state === "saved" && <span className="text-emerald-700 dark:text-emerald-400">Saved</span>}
        {state === "error" && (
          <span role="alert" className="text-rose-700 dark:text-rose-400">
            Could not save the status. {error ?? ""}
          </span>
        )}
      </span>
    </div>
  );
}
