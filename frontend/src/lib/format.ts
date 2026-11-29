import type { GhanaEligibility } from "@/types/contracts";

export const UNKNOWN = "Unknown";

/** "part_time" -> "Part time". null / "unknown" -> "Unknown". */
export function humanize(value: string | null | undefined): string {
  if (!value || value === "unknown") return UNKNOWN;
  const s = value.replace(/_/g, " ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function num(v: string): string {
  const n = Number(v);
  return Number.isFinite(n) ? n.toLocaleString("en-US") : v;
}

/** Shows the amount in the post's own currency. Never converts. */
export function formatMoney(min: string | null, max: string | null, currency: string | null): string {
  if (min === null && max === null) return UNKNOWN;
  const cur = currency ?? "currency unknown";
  if (min !== null && max !== null && min !== max) return `${cur} ${num(min)}-${num(max)}`;
  return `${cur} ${num((min ?? max) as string)}`;
}

export function relativeTime(iso: string | null | undefined, now: number = Date.now()): string {
  if (!iso) return UNKNOWN;
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return UNKNOWN;
  const mins = Math.max(0, Math.round((now - t) / 60000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.round(mins / 60);
  if (hours < 48) return `${hours}h ago`;
  return `${Math.round(hours / 24)}d ago`;
}

export function ghanaLabel(g: GhanaEligibility): string {
  return `Ghana: ${g === "unknown" ? UNKNOWN : g}`;
}

export function errorMessage(e: unknown): string {
  return e instanceof Error ? e.message : "Something went wrong.";
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return UNKNOWN;
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return UNKNOWN;
  return new Date(t).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" });
}
