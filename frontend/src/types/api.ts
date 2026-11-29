import type { Bucket, Opportunity, OpportunityStatus } from "./contracts";

export interface ScanCounts {
  fetched: number;
  new: number;
  duplicates: number;
  evaluated: number;
  strong: number;
  possible: number;
  low: number;
  excluded: number;
}

export interface ScanRun {
  id: string;
  state: "running" | "done" | "failed";
  started_at: string;
  finished_at: string | null;
  counts: ScanCounts;
  errors: string[];
}

export interface OpportunityList {
  items: Opportunity[];
  total: number;
}

export interface ListParams {
  bucket?: Bucket;
  status?: OpportunityStatus;
  q?: string;
  sort?: "score" | "newest";
}
