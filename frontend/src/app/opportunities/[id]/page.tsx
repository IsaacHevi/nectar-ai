"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { getOpportunity, updateStatus } from "@/lib/api";
import { errorMessage, formatDate, formatMoney, humanize, relativeTime, UNKNOWN } from "@/lib/format";
import { BucketBadge, ErrorBox, Spinner } from "@/components/ui";
import ScoreBars from "@/components/ScoreBars";
import FilterList from "@/components/FilterList";
import EvidenceList from "@/components/EvidenceList";
import StatusSelect, { type SaveState } from "@/components/StatusSelect";
import CopyButton from "@/components/CopyButton";
import { scoreTotal, type Opportunity, type OpportunityStatus } from "@/types/contracts";

const EMAIL = /^(mailto:)?[^\s@]+@[^\s@]+\.[^\s@]+$/i;
const HTTP = /^https?:\/\//i;

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-md border border-stone-200 p-4 dark:border-stone-800">
      <h2 className="mb-3 font-medium">{title}</h2>
      {children}
    </section>
  );
}

function Chips({ items, empty }: { items: string[]; empty: string }) {
  if (items.length === 0) return <p className="text-sm text-stone-600 dark:text-stone-400">{empty}</p>;
  return (
    <ul className="flex flex-wrap gap-2">
      {items.map((s, i) => (
        <li key={i} className="rounded bg-stone-200 px-2 py-0.5 text-sm dark:bg-stone-800">{s}</li>
      ))}
    </ul>
  );
}

function ApplicationValue({ value }: { value: string | null }) {
  if (!value) return <span>{UNKNOWN}</span>;
  const v = value.trim();
  if (HTTP.test(v)) {
    return (
      <a href={v} target="_blank" rel="noopener noreferrer" className="break-all font-medium text-amber-700 underline dark:text-amber-400">
        {v}
      </a>
    );
  }
  const text = EMAIL.test(v) ? v.replace(/^mailto:/i, "") : v;
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      <span className="break-all">{text}</span>
      <CopyButton text={text} />
    </span>
  );
}

export default function OpportunityDetailPage() {
  const params = useParams();
  const id = String(params?.id ?? "");
  const [opp, setOpp] = useState<Opportunity | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [save, setSave] = useState<SaveState>("idle");
  const [saveError, setSaveError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setOpp(null);
    setError(null);
    setSave("idle");
    getOpportunity(id)
      .then((o) => { if (!cancelled) setOpp(o); })
      .catch((e) => { if (!cancelled) setError(errorMessage(e)); });
    return () => { cancelled = true; };
  }, [id, attempt]);

  async function onStatus(next: OpportunityStatus) {
    if (!opp) return;
    setSave("saving");
    setSaveError(null);
    try {
      setOpp(await updateStatus(opp.id, next));
      setSave("saved");
    } catch (e) {
      setSave("error");
      setSaveError(errorMessage(e));
    }
  }

  const back = (
    <Link href="/opportunities" className="text-sm text-amber-700 underline dark:text-amber-400">Back to opportunities</Link>
  );

  if (error) {
    const notFound = /not found|\(404\)/i.test(error);
    return (
      <div className="mx-auto max-w-4xl space-y-4">
        {back}
        {notFound ? (
          <ErrorBox message="This opportunity was not found. It may have been removed." />
        ) : (
          <ErrorBox message={error} onRetry={() => setAttempt((n) => n + 1)} />
        )}
      </div>
    );
  }
  if (!opp) {
    return (
      <div className="mx-auto max-w-4xl space-y-4">
        {back}
        <Spinner label="Loading opportunity" />
      </div>
    );
  }

  const ai = opp.ai;
  const facts: [string, React.ReactNode][] = [
    ["Work type", humanize(opp.work_type)],
    ["Payment status", humanize(opp.payment_status)],
    ["Budget", formatMoney(opp.budget_min, opp.budget_max, opp.budget_currency)],
    ["Remote status", humanize(opp.remote_status)],
    ["Ghana eligibility", humanize(opp.ghana_eligibility)],
    ["Application method", humanize(opp.application_method)],
    ["Application deadline", formatDate(opp.application_deadline)],
    ["Organization", opp.organization ?? UNKNOWN],
    ["Posted", opp.posted_at ? `${formatDate(opp.posted_at)} (${relativeTime(opp.posted_at)})` : UNKNOWN],
    ["Last checked", opp.last_checked_at ? `${formatDate(opp.last_checked_at)} (${relativeTime(opp.last_checked_at)})` : UNKNOWN],
  ];

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      {back}

      <header className="space-y-2">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h1 className="font-serif text-3xl font-semibold">{opp.title}</h1>
            <p className="text-stone-600 dark:text-stone-400">{opp.organization ?? UNKNOWN}</p>
          </div>
          <div className="flex items-center gap-3">
            <BucketBadge bucket={opp.bucket} />
            <span className="text-lg font-semibold tabular-nums">
              {opp.score ? `${scoreTotal(opp.score)} / 100` : "Not scored"}
            </span>
          </div>
        </div>
        <a
          href={opp.source_url} target="_blank" rel="noopener noreferrer"
          className="inline-block text-sm font-medium text-amber-700 underline dark:text-amber-400"
        >
          Open original
        </a>
      </header>

      <StatusSelect value={opp.status} onChange={onStatus} state={save} error={saveError} />

      <Card title="Score breakdown"><ScoreBars score={opp.score} /></Card>

      <Card title="Hard filters">
        <FilterList results={opp.filter_results} overall={opp.hard_filter_result} />
      </Card>

      <Card title="AI assessment">
        {ai.state === "pending" && <p className="text-sm">Not evaluated yet.</p>}
        {ai.state === "unavailable" && <p className="text-sm">AI unavailable (quota or setup). Ranked without AI.</p>}
        {ai.state === "failed" && <p className="text-sm">AI output was invalid. Needs manual review.</p>}
        {ai.state === "done" && (
          <div className="space-y-4 text-sm">
            <p>{ai.summary ?? UNKNOWN}</p>
            <dl className="grid grid-cols-2 gap-x-6 gap-y-1 sm:grid-cols-3">
              <div><dt className="text-stone-500 dark:text-stone-400">Fit score</dt><dd>{ai.fit_score === null ? UNKNOWN : `${ai.fit_score} / 100`}</dd></div>
              <div><dt className="text-stone-500 dark:text-stone-400">Confidence</dt><dd>{ai.confidence === null ? UNKNOWN : `${Math.round(ai.confidence * 100)}%`}</dd></div>
              <div><dt className="text-stone-500 dark:text-stone-400">Recommendation</dt><dd>{humanize(ai.recommendation)}</dd></div>
            </dl>
            <div><h3 className="mb-1 font-medium">Reason</h3><p>{ai.reason ?? UNKNOWN}</p></div>
            <div><h3 className="mb-1 font-medium">Matched skills</h3><Chips items={ai.matched_skills} empty="None matched." /></div>
            <div><h3 className="mb-1 font-medium">Missing requirements</h3><Chips items={ai.missing_requirements} empty="None listed." /></div>
            <div><h3 className="mb-1 font-medium">Risk flags</h3><Chips items={ai.risk_flags} empty="None flagged." /></div>
            <div><h3 className="mb-2 font-medium">Evidence</h3><EvidenceList items={ai.evidence} /></div>
          </div>
        )}
      </Card>

      <Card title="Facts">
        <table className="w-full text-sm">
          <tbody className="divide-y divide-stone-200 dark:divide-stone-800">
            {facts.map(([k, v]) => (
              <tr key={k}>
                <th scope="row" className="w-1/3 py-2 pr-4 text-left font-normal text-stone-500 dark:text-stone-400">{k}</th>
                <td className="py-2">{v}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <Card title="Application">
        <p className="text-sm">
          <span className="text-stone-500 dark:text-stone-400">Where to apply: </span>
          <ApplicationValue value={opp.application_url} />
        </p>
        <p className="mt-3 text-sm text-stone-600 dark:text-stone-400">Nectar never applies for you.</p>
      </Card>

      <details className="rounded-md border border-stone-200 p-4 dark:border-stone-800">
        <summary className="cursor-pointer font-medium">Full original post</summary>
        <pre className="mt-3 whitespace-pre-wrap break-words font-sans text-sm">{opp.description_text}</pre>
      </details>
    </div>
  );
}
