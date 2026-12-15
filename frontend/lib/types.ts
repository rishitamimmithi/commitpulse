// Mirrors backend/app/schemas.py — the ONE place these types live.
// If you change schemas.py, change this file too (or generate it — see docs/ROADMAP.md).

export type RiskLevel = "low" | "medium" | "high";

export interface Risk {
  score: number;
  level: RiskLevel;
  reasons: string[];
}

export type CommitType =
  | "feat" | "fix" | "refactor" | "docs" | "test" | "chore" | "perf" | "style" | "merge" | "other";

export interface Commit {
  sha: string;
  short_sha: string;
  message: string;
  author_id: string;
  author_name: string;
  date_utc: string;
  hour_local: number;
  tz_offset_minutes: number;
  additions: number;
  deletions: number;
  churn: number;
  files_changed: number;
  polyglot_index: number;
  is_merge: boolean;
  is_bot: boolean;
  is_fix: boolean;
  offhours: boolean;
  interval_hours: number | null;
  complexity_score: number;
  commit_type: CommitType | string;
  commit_type_source: "conventional" | "model" | "rules" | "merge";
  risk: Risk;
  mood: string | null;
}

export interface Author {
  id: string;
  name: string;
  commits: number;
  share: number;
  avg_churn: number;
  offhours_ratio: number;
  refactor_ratio: number;
  fix_ratio: number;
  archetype: string;
  instrument: string;
  dna_vector: number[];
}

export interface RepoKey {
  root: string;
  mode: string;
  character: string;
}

export interface Forecast {
  method: string;
  weekly_history: { week: string; commits: number }[];
  next_weeks: { week: string; expected: number }[];
  dormancy_risk: number;
  history_weeks_used: number;
}

export interface ModelInfo {
  risk_model: string;
  risk_trained: boolean;
  risk_metrics: Record<string, number>;
  commit_type_model: string;
}

export interface AnalysisResult {
  repo: {
    owner: string;
    name: string;
    head_sha: string;
    total_commits: number;
    analyzed_commits: number;
    key: RepoKey;
  };
  commits: Commit[]; // oldest → newest
  authors: Author[];
  type_breakdown: Record<string, number>;
  forecast: Forecast;
  bus_factor: number;
  models: ModelInfo;
}

export interface JobStatus {
  job_id: string;
  status: "queued" | "running" | "done" | "error";
  stage: string;
  progress: number;
  error: string | null;
  result: AnalysisResult | null;
}

export const TYPE_COLORS: Record<string, string> = {
  feat: "#10b981",
  fix: "#ef4444",
  refactor: "#3b82f6",
  docs: "#a78bfa",
  test: "#f59e0b",
  perf: "#06b6d4",
  chore: "#71717a",
  style: "#ec4899",
  merge: "#52525b",
  other: "#64748b",
};

export const RISK_COLORS: Record<RiskLevel, string> = {
  low: "#22c55e",
  medium: "#f59e0b",
  high: "#ef4444",
};
