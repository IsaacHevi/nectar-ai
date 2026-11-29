"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { listOpportunities } from "@/lib/api";
import { errorMessage, formatMoney, ghanaLabel, humanize, relativeTime } from "@/lib/format";
import { BucketBadge, ErrorBox, Spinner, scoreText } from "@/components/ui";
import {
  BUCKETS, OPPORTUNITY_STATUSES, scoreTotal,
  type Bucket, type Opportunity, type OpportunityStatus,
} from "@/types/contracts";

const field =
  "rounded-md border border-stone-300 bg-white px-3 py-2 text-sm dark:border-stone-700 dark:bg-stone-900";

export default function OpportunitiesPage() {
  const [bucket, setBucket] = useState<Bucket | "">("");
  const [status, setStatus] = useState<OpportunityStatus | "">("");
  const [sort, setSort] = useState<"score" | "newest">("score");
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [items, setItems] = useState<Opportunity[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  // Start from ?bucket= when linked from the Overview cards.
  useEffect(() => {
    const b = new URLSearchParams(window.location.search).get("bucket");
    if (b && (BUCKETS as string[]).includes(b)) setBucket(b as Bucket);
  }, []);

  useEffect(() => {
    const t = setTimeout(() => setQ(text), 250);
    return () => clearTimeout(t);
  }, [text]);

  const load = useCallback(() => setAttempt((n) => n + 1), []);

  useEffect(() => {
    let cancelled = false;
    setItems(null);
    setError(null);
    listOpportunities({ bucket: bucket || undefined, status: status || undefined, q: q || undefined, sort })
      .then((r) => { if (!cancelled) setItems(r.items); })
      .catch((e) => { if (!cancelled) setError(errorMessage(e)); });
    return () => { cancelled = true; };
  }, [bucket, status, q, sort, attempt]);

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Opportunities</h1>

      <div className="flex flex-wrap gap-3">
        <input
          type="search" value={text} onChange={(e) => setText(e.target.value)}
          placeholder="Search title, company, skills" aria-label="Search" className={`${field} min-w-[14rem] flex-1`}
        />
        <select aria-label="Bucket" value={bucket} onChange={(e) => setBucket(e.target.value as Bucket | "")} className={field}>
          <option value="">All buckets</option>
          {BUCKETS.map((b) => <option key={b} value={b}>{humanize(b)}</option>)}
        </select>
        <select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value as OpportunityStatus | "")} className={field}>
          <option value="">All statuses</option>
          {OPPORTUNITY_STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
        </select>
        <select aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value as "score" | "newest")} className={field}>
          <option value="score">Sort: score</option>
          <option value="newest">Sort: newest</option>
        </select>
      </div>

      {error && <ErrorBox message={error} onRetry={load} />}
      {!items && !error && <Spinner label="Loading opportunities" />}
      {items && items.length === 0 && (
        <p className="rounded-md border border-dashed border-stone-300 p-6 text-sm text-stone-600 dark:border-stone-700 dark:text-stone-400">
          No opportunities match these filters. Clear the search or choose All buckets and All statuses.
        </p>
      )}

      <ul className="space-y-3">
        {items?.map((o) => (
          <li key={o.id} className="rounded-md border border-stone-200 p-4 dark:border-stone-800">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <Link href={`/opportunities/${o.id}`} className="font-medium hover:underline">{o.title}</Link>
                <p className="text-sm text-stone-600 dark:text-stone-400">{o.organization ?? "Unknown"}</p>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <BucketBadge bucket={o.bucket} />
                <span className="w-16 text-right text-sm font-medium tabular-nums">
                  {o.score ? scoreTotal(o.score) : scoreText(null)}
                </span>
              </div>
            </div>
            <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-3">
              <Item k="Work type" v={humanize(o.work_type)} />
              <Item k="Payment" v={humanize(o.payment_status)} />
              <Item k="Budget" v={formatMoney(o.budget_min, o.budget_max, o.budget_currency)} />
              <Item k="Eligibility" v={ghanaLabel(o.ghana_eligibility)} />
              <Item k="Status" v={humanize(o.status)} />
              <Item k="Posted" v={relativeTime(o.posted_at)} />
            </dl>
            <a
              href={o.source_url} target="_blank" rel="noopener noreferrer"
              className="mt-3 inline-block text-sm font-medium text-amber-700 underline dark:text-amber-400"
            >
              Open original
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Item({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex gap-2">
      <dt className="text-stone-500 dark:text-stone-400">{k}</dt>
      <dd>{v}</dd>
    </div>
  );
}
