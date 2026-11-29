"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { getProfile, saveProfile } from "@/lib/api";
import { errorMessage, humanize } from "@/lib/format";
import { ErrorBox, Spinner } from "@/components/ui";
import TagInput from "@/components/TagInput";
import type { UserProfile, WorkType } from "@/types/contracts";

const TYPES: WorkType[] = ["freelance", "contract", "part_time", "full_time", "bounty"];

interface Form {
  base_country: string;
  remote_only: boolean;
  allow_hybrid: boolean;
  availability: string;
  portfolio_url: string;
  skills: string[];
  seniority: string;
  opportunity_types: WorkType[];
  min_budget: string;
  excluded_countries: string[];
  freshness_hours: string;
  strong_threshold: string;
  possible_threshold: string;
}

const toForm = (p: UserProfile): Form => ({
  base_country: p.base_country,
  remote_only: p.remote_only,
  allow_hybrid: p.allow_hybrid,
  availability: p.availability,
  portfolio_url: p.portfolio_url,
  skills: p.skills,
  seniority: p.seniority ?? "",
  opportunity_types: p.opportunity_types,
  min_budget: p.min_budget ?? "",
  excluded_countries: p.excluded_countries,
  freshness_hours: String(p.freshness_hours),
  strong_threshold: String(p.strong_threshold),
  possible_threshold: String(p.possible_threshold),
});

// `version` and untouched fields (preferred_timezones) come from the loaded profile. The backend owns version.
const toProfile = (base: UserProfile, f: Form): UserProfile => ({
  ...base,
  base_country: f.base_country.trim(),
  remote_only: f.remote_only,
  allow_hybrid: f.allow_hybrid,
  availability: f.availability.trim(),
  portfolio_url: f.portfolio_url.trim(),
  skills: f.skills,
  seniority: f.seniority.trim() || null,
  opportunity_types: f.opportunity_types,
  min_budget: f.min_budget.trim() || null,
  excluded_countries: f.excluded_countries,
  freshness_hours: Number(f.freshness_hours),
  strong_threshold: Number(f.strong_threshold),
  possible_threshold: Number(f.possible_threshold),
});

function validate(f: Form): Record<string, string> {
  const e: Record<string, string> = {};
  if (!/^https?:\/\//i.test(f.portfolio_url.trim())) e.portfolio_url = "Portfolio URL must start with http:// or https://.";
  if (!/^\d+$/.test(f.freshness_hours.trim()) || Number(f.freshness_hours) < 1) e.freshness_hours = "Enter a whole number of hours, 1 or more.";
  const strongOk = /^\d+$/.test(f.strong_threshold.trim()) && Number(f.strong_threshold) <= 100;
  const possOk = /^\d+$/.test(f.possible_threshold.trim()) && Number(f.possible_threshold) <= 100;
  if (!strongOk) e.strong_threshold = "Enter a whole number from 0 to 100.";
  if (!possOk) e.possible_threshold = "Enter a whole number from 0 to 100.";
  if (strongOk && possOk && Number(f.possible_threshold) >= Number(f.strong_threshold)) {
    e.possible_threshold = "Possible threshold must be lower than the strong threshold.";
  }
  const mb = f.min_budget.trim();
  if (mb !== "" && !/^\d+(\.\d+)?$/.test(mb)) e.min_budget = "Enter a number, or leave empty.";
  return e;
}

const input = "w-full rounded-md border border-stone-300 bg-white px-3 py-2 text-sm dark:border-stone-700 dark:bg-stone-900";

function Field({ id, label, error, hint, children }: {
  id: string; label: string; error?: string; hint?: string; children: React.ReactNode;
}) {
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-medium">{label}</label>
      {children}
      {hint && !error && <p className="mt-1 text-xs text-stone-500 dark:text-stone-400">{hint}</p>}
      {error && <p role="alert" className="mt-1 text-xs text-rose-700 dark:text-rose-400">{error}</p>}
    </div>
  );
}

export default function ProfilePage() {
  const [base, setBase] = useState<UserProfile | null>(null);
  const [form, setForm] = useState<Form | null>(null);
  const [clean, setClean] = useState("");
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [savedVersion, setSavedVersion] = useState<number | null>(null);

  const load = useCallback(() => {
    setLoadError(null);
    getProfile()
      .then((p) => {
        const f = toForm(p);
        setBase(p);
        setForm(f);
        setClean(JSON.stringify(f));
      })
      .catch((e) => setLoadError(errorMessage(e)));
  }, []);
  useEffect(load, [load]);

  const dirty = form !== null && JSON.stringify(form) !== clean;
  const errors = useMemo(() => (form ? validate(form) : {}), [form]);
  const hasErrors = Object.keys(errors).length > 0;

  // Warn before leaving with unsaved changes: tab close/reload, and in-app links.
  useEffect(() => {
    if (!dirty) return;
    const onBefore = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ""; };
    const onClick = (e: MouseEvent) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey) return;
      const a = (e.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (!a || a.target === "_blank") return;
      const url = new URL(a.href, window.location.href);
      if (url.origin !== window.location.origin || url.pathname === window.location.pathname) return;
      if (!window.confirm("You have unsaved changes. Leave this page and discard them?")) {
        e.preventDefault();
        e.stopPropagation();
      }
    };
    window.addEventListener("beforeunload", onBefore);
    document.addEventListener("click", onClick, true);
    return () => {
      window.removeEventListener("beforeunload", onBefore);
      document.removeEventListener("click", onClick, true);
    };
  }, [dirty]);

  function update<K extends keyof Form>(key: K, value: Form[K]) {
    setForm((f) => (f ? { ...f, [key]: value } : f));
    setSavedVersion(null);
  }

  async function onSave(e: React.FormEvent) {
    e.preventDefault();
    if (!base || !form || hasErrors) return;
    setSaving(true);
    setSaveError(null);
    try {
      const saved = await saveProfile(toProfile(base, form));
      const f = toForm(saved);
      setBase(saved);
      setForm(f);
      setClean(JSON.stringify(f));
      setSavedVersion(saved.version);
    } catch (err) {
      setSaveError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  if (loadError) {
    return (
      <div className="mx-auto max-w-2xl space-y-4">
        <h1 className="font-serif text-3xl font-semibold">Profile</h1>
        <ErrorBox message={loadError} onRetry={load} />
      </div>
    );
  }
  if (!form) {
    return (
      <div className="mx-auto max-w-2xl space-y-4">
        <h1 className="font-serif text-3xl font-semibold">Profile</h1>
        <Spinner label="Loading profile" />
      </div>
    );
  }

  return (
    <form onSubmit={onSave} className="mx-auto max-w-2xl space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Profile</h1>

      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="base_country" label="Base country">
          <input id="base_country" className={input} value={form.base_country} onChange={(e) => update("base_country", e.target.value)} />
        </Field>
        <Field id="availability" label="Availability">
          <input id="availability" className={input} value={form.availability} onChange={(e) => update("availability", e.target.value)} />
        </Field>
        <Field id="seniority" label="Seniority" hint="Optional.">
          <input id="seniority" className={input} value={form.seniority} onChange={(e) => update("seniority", e.target.value)} />
        </Field>
        <Field id="portfolio_url" label="Portfolio URL" error={errors.portfolio_url}>
          <input id="portfolio_url" className={input} value={form.portfolio_url} onChange={(e) => update("portfolio_url", e.target.value)} />
        </Field>
      </div>

      <div className="flex flex-wrap gap-6 text-sm">
        <label className="inline-flex items-center gap-2">
          <input type="checkbox" checked={form.remote_only} onChange={(e) => update("remote_only", e.target.checked)} />
          Remote only
        </label>
        <label className="inline-flex items-center gap-2">
          <input type="checkbox" checked={form.allow_hybrid} onChange={(e) => update("allow_hybrid", e.target.checked)} />
          Allow hybrid
        </label>
      </div>

      <TagInput label="Skills" values={form.skills} onChange={(v) => update("skills", v)} placeholder="Add a skill" />

      <fieldset>
        <legend className="mb-1 text-sm font-medium">Opportunity types</legend>
        <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
          {TYPES.map((t) => (
            <label key={t} className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={form.opportunity_types.includes(t)}
                onChange={(e) =>
                  update("opportunity_types", e.target.checked
                    ? [...form.opportunity_types, t]
                    : form.opportunity_types.filter((x) => x !== t))
                }
              />
              {humanize(t)}
            </label>
          ))}
        </div>
      </fieldset>

      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="min_budget" label="Minimum budget" error={errors.min_budget} hint="Optional. Compared in the post's own currency, never converted.">
          <input id="min_budget" inputMode="decimal" className={input} value={form.min_budget} onChange={(e) => update("min_budget", e.target.value)} />
        </Field>
        <Field id="freshness_hours" label="Freshness (hours)" error={errors.freshness_hours}>
          <input id="freshness_hours" inputMode="numeric" className={input} value={form.freshness_hours} onChange={(e) => update("freshness_hours", e.target.value)} />
        </Field>
        <Field id="strong_threshold" label="Strong threshold" error={errors.strong_threshold}>
          <input id="strong_threshold" inputMode="numeric" className={input} value={form.strong_threshold} onChange={(e) => update("strong_threshold", e.target.value)} />
        </Field>
        <Field id="possible_threshold" label="Possible threshold" error={errors.possible_threshold}>
          <input id="possible_threshold" inputMode="numeric" className={input} value={form.possible_threshold} onChange={(e) => update("possible_threshold", e.target.value)} />
        </Field>
      </div>

      <TagInput label="Excluded countries" values={form.excluded_countries} onChange={(v) => update("excluded_countries", v)} placeholder="Add a country" />

      {saveError && <ErrorBox message={`Could not save the profile. ${saveError}`} />}
      {savedVersion !== null && (
        <p role="status" className="text-sm text-emerald-700 dark:text-emerald-400">
          Saved. Changes apply to the next scan. (Profile version {savedVersion})
        </p>
      )}

      <div className="flex items-center gap-3">
        <button
          type="submit"
          disabled={saving || hasErrors || !dirty}
          className="rounded-md bg-amber-600 px-4 py-2 text-sm font-medium text-white hover:bg-amber-700 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-amber-500 dark:text-stone-950 dark:hover:bg-amber-400"
        >
          {saving ? "Saving" : "Save profile"}
        </button>
        {dirty && <span className="text-sm text-stone-600 dark:text-stone-400">Unsaved changes</span>}
      </div>
    </form>
  );
}
