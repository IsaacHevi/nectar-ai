// The ONLY place in the app that fetches data.
import type { Bucket, Opportunity, OpportunityStatus, UserProfile } from "@/types/contracts";
import type { ListParams, OpportunityList, ScanRun } from "@/types/api";
import rawOpportunities from "@/mock/opportunities.json";
import rawProfile from "@/mock/profile.json";

const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK === "true";
const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

const BUCKET_RANK: Record<Bucket, number> = { strong: 0, possible: 1, low: 2, excluded: 3 };

// ------------------------------------------------------------------ mock mode
// Mock dates are written relative to this moment, then shifted so "age" looks current.
const MOCK_EPOCH = Date.parse("2026-11-29T12:00:00Z");
const DATE_KEYS = [
  "posted_at", "discovered_at", "last_seen_at", "last_checked_at",
  "application_deadline", "created_at", "updated_at",
];

let mockOpps: Opportunity[] | null = null;
let mockProfile: UserProfile | null = null;
let mockScan: ScanRun | null = null;

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v)) as T;

function shiftDate(iso: unknown, shift: number): unknown {
  return typeof iso === "string" ? new Date(Date.parse(iso) + shift).toISOString() : iso;
}

function mockStore(): Opportunity[] {
  if (!mockOpps) {
    const shift = Date.now() - MOCK_EPOCH;
    mockOpps = (rawOpportunities as unknown as Opportunity[]).map((o) => {
      const c = clone(o);
      const rec = c as unknown as Record<string, unknown>;
      for (const k of DATE_KEYS) rec[k] = shiftDate(rec[k], shift);
      c.ai.evaluated_at = shiftDate(c.ai.evaluated_at, shift) as string | null;
      return c;
    });
  }
  return mockOpps;
}

function totalOf(o: Opportunity): number | null {
  if (!o.score) return null;
  const s = o.score;
  return s.skill_match + s.work_type + s.eligibility_clarity + s.payment_clarity +
    s.freshness + s.seniority_fit + s.application_route;
}

function whenOf(o: Opportunity): number {
  return Date.parse(o.posted_at ?? o.discovered_at) || 0;
}

function mockList(params: ListParams): OpportunityList {
  const q = params.q?.trim().toLowerCase();
  let items = mockStore().filter((o) => {
    if (params.bucket && o.bucket !== params.bucket) return false;
    if (params.status && o.status !== params.status) return false;
    if (q) {
      const hay = [o.title, o.organization ?? "", o.description_text, ...o.skills].join(" ").toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
  items = [...items].sort((a, b) => {
    if (params.sort === "newest") return whenOf(b) - whenOf(a);
    const ra = a.bucket ? BUCKET_RANK[a.bucket] : 4;
    const rb = b.bucket ? BUCKET_RANK[b.bucket] : 4;
    if (ra !== rb) return ra - rb;
    return (totalOf(b) ?? -1) - (totalOf(a) ?? -1);
  });
  return { items: clone(items), total: items.length };
}

function mockScanCounts(): ScanRun["counts"] {
  const all = mockStore();
  const n = (b: Bucket) => all.filter((o) => o.bucket === b).length;
  return {
    fetched: 41, new: 4, duplicates: 37,
    evaluated: all.filter((o) => o.ai.state === "done").length,
    strong: n("strong"), possible: n("possible"), low: n("low"), excluded: n("excluded"),
  };
}

// ------------------------------------------------------------------ real mode
async function request<T>(path: string, init?: RequestInit, nullOn404 = false, jsonOnStatus: number[] = []): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: init?.body ? { "Content-Type": "application/json" } : undefined,
      cache: "no-store",
    });
  } catch {
    throw new Error(`Cannot reach the API at ${API_URL}. Is the backend running?`);
  }
  if (nullOn404 && res.status === 404) return null as T;
  if (!res.ok && !jsonOnStatus.includes(res.status)) throw new Error(`The API returned an error (${res.status}) for ${path}.`);
  return (await res.json()) as T;
}

// ------------------------------------------------------------------ public API
export async function listOpportunities(params: ListParams = {}): Promise<OpportunityList> {
  if (USE_MOCK) {
    await sleep(250);
    return mockList(params);
  }
  const qs = new URLSearchParams({
    bucket: params.bucket ?? "", status: params.status ?? "", q: params.q ?? "", sort: params.sort ?? "",
  });
  const data = await request<OpportunityList | Opportunity[]>(`/api/opportunities?${qs.toString()}`);
  return Array.isArray(data) ? { items: data, total: data.length } : data;
}

export async function getOpportunity(id: string): Promise<Opportunity> {
  if (USE_MOCK) {
    await sleep(150);
    const found = mockStore().find((o) => o.id === id);
    if (!found) throw new Error("Opportunity not found.");
    return clone(found);
  }
  return request<Opportunity>(`/api/opportunities/${encodeURIComponent(id)}`);
}

export async function updateStatus(id: string, status: OpportunityStatus): Promise<Opportunity> {
  if (USE_MOCK) {
    await sleep(150);
    const found = mockStore().find((o) => o.id === id);
    if (!found) throw new Error("Opportunity not found.");
    found.status = status;
    found.updated_at = new Date().toISOString();
    return clone(found);
  }
  return request<Opportunity>(`/api/opportunities/${encodeURIComponent(id)}/status`, {
    method: "PATCH",
    body: JSON.stringify({ status }),
  });
}

export async function startScan(): Promise<ScanRun> {
  if (USE_MOCK) {
    await sleep(150);
    const run: ScanRun = {
      id: `scan-${Date.now()}`, state: "running", started_at: new Date().toISOString(),
      finished_at: null,
      counts: { fetched: 0, new: 0, duplicates: 0, evaluated: 0, strong: 0, possible: 0, low: 0, excluded: 0 },
      errors: [],
    };
    mockScan = run;
    setTimeout(() => {
      if (mockScan?.id !== run.id) return;
      mockScan = { ...run, state: "done", finished_at: new Date().toISOString(), counts: mockScanCounts() };
    }, 4000);
    return clone(run);
  }
  return request<ScanRun>("/api/scans", { method: "POST" }, false, [409]);
}

export async function getLatestScan(): Promise<ScanRun | null> {
  if (USE_MOCK) {
    await sleep(100);
    return mockScan ? clone(mockScan) : null;
  }
  return request<ScanRun | null>("/api/scans/latest", undefined, true);
}

export async function getProfile(): Promise<UserProfile> {
  if (USE_MOCK) {
    await sleep(150);
    if (!mockProfile) mockProfile = clone(rawProfile as unknown as UserProfile);
    return clone(mockProfile);
  }
  return request<UserProfile>("/api/profile");
}

export async function saveProfile(profile: UserProfile): Promise<UserProfile> {
  if (USE_MOCK) {
    await sleep(200);
    mockProfile = { ...clone(profile), version: profile.version + 1 };
    return clone(mockProfile);
  }
  return request<UserProfile>("/api/profile", { method: "PUT", body: JSON.stringify(profile) });
}
