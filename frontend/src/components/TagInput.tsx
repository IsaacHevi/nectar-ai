"use client";
import { useId, useState } from "react";

export default function TagInput({
  label, values, onChange, placeholder,
}: {
  label: string;
  values: string[];
  onChange: (next: string[]) => void;
  placeholder?: string;
}) {
  const id = useId();
  const [text, setText] = useState("");

  function add() {
    const v = text.trim();
    if (!v) return;
    if (!values.some((x) => x.toLowerCase() === v.toLowerCase())) onChange([...values, v]);
    setText("");
  }

  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-medium">
        {label} <span className="font-normal text-stone-500 dark:text-stone-400">(press Enter to add)</span>
      </label>
      <div className="flex flex-wrap items-center gap-2 rounded-md border border-stone-300 bg-white p-2 dark:border-stone-700 dark:bg-stone-900">
        {values.map((v) => (
          <span key={v} className="inline-flex items-center gap-1 rounded bg-stone-200 px-2 py-0.5 text-sm dark:bg-stone-800">
            {v}
            <button
              type="button" aria-label={`Remove ${v}`}
              onClick={() => onChange(values.filter((x) => x !== v))}
              className="px-1 text-stone-600 hover:text-rose-700 dark:text-stone-400 dark:hover:text-rose-400"
            >
              x
            </button>
          </span>
        ))}
        <input
          id={id} value={text} placeholder={placeholder}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              add();
            }
          }}
          className="min-w-[8rem] flex-1 bg-transparent px-1 py-0.5 text-sm outline-none"
        />
      </div>
    </div>
  );
}
