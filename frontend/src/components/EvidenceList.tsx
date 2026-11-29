import type { Evidence } from "@/types/contracts";

export default function EvidenceList({ items }: { items: Evidence[] }) {
  if (items.length === 0) {
    return <p className="text-sm text-stone-600 dark:text-stone-400">No evidence quotes.</p>;
  }
  return (
    <ul className="space-y-3">
      {items.map((e, i) => (
        <li key={i} className="text-sm">
          <p className="font-medium">{e.claim}</p>
          <blockquote className="mt-1 border-l-2 border-amber-600 pl-3 text-stone-700 dark:border-amber-500 dark:text-stone-300">
            {e.quote}
          </blockquote>
        </li>
      ))}
    </ul>
  );
}
