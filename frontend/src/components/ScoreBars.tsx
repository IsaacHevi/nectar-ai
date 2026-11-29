import { humanize } from "@/lib/format";
import { scoreTotal, type ScoreBreakdown } from "@/types/contracts";

const ROWS: { key: keyof ScoreBreakdown; cap: number }[] = [
  { key: "skill_match", cap: 30 },
  { key: "work_type", cap: 15 },
  { key: "eligibility_clarity", cap: 15 },
  { key: "payment_clarity", cap: 15 },
  { key: "freshness", cap: 10 },
  { key: "seniority_fit", cap: 10 },
  { key: "application_route", cap: 5 },
];

export default function ScoreBars({ score }: { score: ScoreBreakdown | null }) {
  if (!score) {
    return <p className="text-sm text-stone-600 dark:text-stone-400">Not scored yet.</p>;
  }
  return (
    <div className="space-y-3">
      {ROWS.map(({ key, cap }) => {
        const value = score[key];
        const pct = Math.min(100, Math.max(0, (value / cap) * 100));
        return (
          <div key={key}>
            <div className="mb-1 flex justify-between text-sm">
              <span>{humanize(key)}</span>
              <span className="tabular-nums">{value} / {cap}</span>
            </div>
            <div
              role="meter" aria-label={humanize(key)} aria-valuemin={0} aria-valuemax={cap} aria-valuenow={value}
              className="h-2 rounded bg-stone-200 dark:bg-stone-800"
            >
              <div className="h-2 rounded bg-amber-600 dark:bg-amber-500" style={{ width: `${pct}%` }} />
            </div>
          </div>
        );
      })}
      <p className="border-t border-stone-200 pt-3 text-sm font-medium dark:border-stone-800">
        Total <span className="tabular-nums">{scoreTotal(score)} / 100</span>
      </p>
    </div>
  );
}
