"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { getLatestScan, listOpportunities, startScan } from "@/lib/api";
import { errorMessage, formatMoney, relativeTime } from "@/lib/format";
import { BucketBadge, ErrorBox, Spinner, scoreText } from "@/components/ui";
import { BUCKETS, scoreTotal, type Opportunity } from "@/types/contracts";
import type { ScanRun } from "@/types/api";

export default function OverviewPage() {
  const [opps, setOpps] = useState<Opportunity[] | null>(null);
  const [scan, setScan] = useState<ScanRun | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  const loadOpps = useCallback(async () => {
    try {
      const r = await listOpportunities({ sort: "score" });
      setOpps(r.items);
      setError(null);
    } catch (e) {
      setError(errorMessage(e));
    }
  }, []);

  useEffect(() => {
    loadOpps();
    getLatestScan().then(setScan).catch((e) => setError(errorMessage(e)));
  }, [loadOpps]);

  const running = scan?.state === "running";

  useEffect(() => {
    if (!running) return;
    const t = setInterval(async () => {
      try {
        const s = await getLatestScan();
        setScan(s);
        if (s && s.state !== "running") loadOpps();
      } catch (e) {
        setError(errorMessage(e));
      }
    }, 1000);
    return () => clearInterval(t);
  }, [running, loadOpps]);

  async function onScan() {
    setStarting(true);
    try {
      setScan(await startScan());
      setError(null);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setStarting(false);
    }
  }

  const top = (opps ?? []).filter((o) => o.bucket !== "excluded").slice(0, 5);

  return (
    <div className="mx-auto max-w-4xl space-y-8">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="font-serif text-3xl font-semibold">Overview</h1>
        <button
          onClick={onScan}
          disabled={running || starting}
          className="rounded-md bg-amber-600 px-4 py-2 text-sm font-medium text-white hover:bg-amber-700 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-amber-500 dark:text-stone-950 dark:hover:bg-amber-400"
        >
          {running || starting ? "Scanning" : "Scan now"}
        </button>
      </header>

      {error && <ErrorBox message={error} onRetry={loadOpps} />}

      <section aria-label="Latest scan" className="rounded-md border border-stone-200 p-4 dark:border-stone-800">
        <h2 className="mb-2 font-medium">Latest scan</h2>
        {!scan && <p className="text-sm text-stone-600 dark:text-stone-400">No scan has run yet. Choose Scan now to check Hacker News.</p>}
        {scan && (
          <div className="space-y-2 text-sm">
            {running ? (
              <Spinner label="Scan running" />
            ) : (
              <p>
                {scan.state === "done" ? "Scan done" : "Scan failed"}, finished {relativeTime(scan.finished_at)}.
              </p>
            )}
            {scan.state === "done" && (
              <dl className="grid grid-cols-2 gap-x-6 gap-y-1 sm:grid-cols-4">
                {(Object.entries(scan.counts) as [string, number][]).map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-2">
                    <dt className="text-stone-600 dark:text-stone-400">{k}</dt>
                    <dd className="font-medium tabular-nums">{v}</dd>
                  </div>
                ))}
              </dl>
            )}
            {scan.errors.length > 0 && (
              <ul role="alert" className="list-disc rounded-md bg-rose-50 p-3 pl-7 text-rose-900 dark:bg-rose-950 dark:text-rose-200">
                {scan.errors.map((m, i) => <li key={i}>{m}</li>)}
              </ul>
            )}
          </div>
        )}
      </section>

      <section aria-label="Opportunities by bucket" className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {BUCKETS.map((b) => (
          <Link
            key={b}
            href={`/opportunities?bucket=${b}`}
            className="rounded-md border border-stone-200 p-4 hover:bg-stone-100 dark:border-stone-800 dark:hover:bg-stone-900"
          >
            <BucketBadge bucket={b} />
            <p className="mt-2 text-3xl font-semibold tabular-nums">
              {opps ? opps.filter((o) => o.bucket === b).length : "-"}
            </p>
          </Link>
        ))}
      </section>

      <section aria-label="Top opportunities">
        <h2 className="mb-3 font-medium">Top opportunities</h2>
        {!opps && !error && <Spinner label="Loading opportunities" />}
        {opps && top.length === 0 && (
          <p className="text-sm text-stone-600 dark:text-stone-400">Nothing to show yet. Run a scan to find opportunities.</p>
        )}
        <ul className="divide-y divide-stone-200 rounded-md border border-stone-200 dark:divide-stone-800 dark:border-stone-800">
          {top.map((o) => (
            <li key={o.id}>
              <Link href={`/opportunities/${o.id}`} className="flex items-center gap-3 p-3 hover:bg-stone-100 dark:hover:bg-stone-900">
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{o.title}</p>
                  <p className="truncate text-sm text-stone-600 dark:text-stone-400">
                    {o.organization ?? "Unknown"} - {formatMoney(o.budget_min, o.budget_max, o.budget_currency)}
                  </p>
                </div>
                <BucketBadge bucket={o.bucket} />
                <span className="w-20 text-right text-sm tabular-nums">{o.score ? scoreTotal(o.score) : scoreText(null)}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
