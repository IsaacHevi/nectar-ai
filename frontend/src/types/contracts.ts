// Mirrors backend/contracts.py (CONTRACT_VERSION = 1). Do not rename fields.
// Dates are ISO 8601 strings. Decimal values are strings. UUIDs are strings.

export type WorkType = "freelance" | "contract" | "part_time" | "full_time" | "bounty" | "unknown";
export type PaymentStatus = "paid" | "unpaid" | "commission_only" | "unknown";
export type RemoteStatus = "remote" | "hybrid" | "onsite" | "unknown";
export type GhanaEligibility = "yes" | "no" | "unknown";
export type FilterOutcome = "pass" | "fail" | "unknown";
export type HardFilterResult = "pass" | "fail" | "review";
export type OpportunityStatus =
  | "new" | "reviewing" | "ready_to_apply" | "applied" | "interview"
  | "rejected" | "won" | "closed" | "dismissed";
export type AiState = "pending" | "done" | "unavailable" | "failed";
export type Bucket = "strong" | "possible" | "low" | "excluded";

export const BUCKETS: Bucket[] = ["strong", "possible", "low", "excluded"];
export const OPPORTUNITY_STATUSES: OpportunityStatus[] = [
  "new", "reviewing", "ready_to_apply", "applied", "interview",
  "rejected", "won", "closed", "dismissed",
];

export interface RawItem {
  source_id: string;
  source_item_id: string | null;
  source_url: string;
  thread: string | null;
  author: string | null;
  text: string;
  posted_at: string | null;
  fetched_at: string;
  extra: Record<string, unknown>;
}

export interface Evidence {
  claim: string;
  quote: string;
  field: string; // default "description"
}

export interface FilterResult {
  filter_name: string; // paid | remote | ghana | freshness | relevance | pay_to_apply | open_status
  outcome: FilterOutcome;
  reason: string;
  evidence: string[];
}

export interface AiAssessment {
  state: AiState;
  summary: string | null;
  work_type: WorkType;
  payment_status: PaymentStatus;
  budget_min: string | null;
  budget_max: string | null;
  budget_currency: string | null;
  remote_status: RemoteStatus;
  ghana_eligibility: GhanaEligibility;
  skills: string[];
  matched_skills: string[];
  missing_requirements: string[];
  application_method: string | null;
  application_url: string | null;
  organization: string | null;
  fit_score: number | null; // 0-100
  confidence: number | null; // 0-1
  risk_flags: string[];
  evidence: Evidence[];
  recommendation: "apply" | "review" | "skip" | null;
  reason: string | null;
  model_name: string | null;
  prompt_version: string | null;
  evaluated_at: string | null;
}

export interface ScoreBreakdown {
  skill_match: number; // 0-30
  work_type: number; // 0-15
  eligibility_clarity: number; // 0-15
  payment_clarity: number; // 0-15
  freshness: number; // 0-10
  seniority_fit: number; // 0-10
  application_route: number; // 0-5
}

// `total` is a Python property, not a field, so compute it on the client.
export function scoreTotal(s: ScoreBreakdown): number {
  return (
    s.skill_match + s.work_type + s.eligibility_clarity + s.payment_clarity +
    s.freshness + s.seniority_fit + s.application_route
  );
}

export interface Opportunity {
  id: string;
  source_id: string;
  source_item_id: string | null;
  source_url: string;
  title: string;
  organization: string | null;
  description_text: string;
  source_excerpt: string | null;
  posted_at: string | null;
  discovered_at: string;
  last_seen_at: string;
  last_checked_at: string | null;
  application_deadline: string | null;

  work_type: WorkType;
  payment_status: PaymentStatus;
  budget_min: string | null;
  budget_max: string | null;
  budget_currency: string | null;
  location_text: string | null;
  remote_status: RemoteStatus;
  eligible_countries: string[] | null;
  excluded_countries: string[] | null;
  ghana_eligibility: GhanaEligibility;
  skills: string[];
  seniority: string | null;
  application_method: string | null;
  application_url: string | null;

  hard_filter_result: HardFilterResult | null;
  filter_results: FilterResult[];
  ai: AiAssessment;
  score: ScoreBreakdown | null;
  bucket: Bucket | null;

  content_hash: string;
  status: OpportunityStatus;
  created_at: string;
  updated_at: string;
}

export interface UserProfile {
  version: number;
  base_country: string;
  remote_only: boolean;
  allow_hybrid: boolean;
  availability: string;
  portfolio_url: string;
  skills: string[];
  seniority: string | null;
  opportunity_types: WorkType[];
  min_budget: string | null;
  excluded_countries: string[];
  preferred_timezones: string[];
  freshness_hours: number;
  strong_threshold: number;
  possible_threshold: number;
}
