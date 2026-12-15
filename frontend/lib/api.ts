import type { AnalysisResult, JobStatus } from "./types";

// Set in frontend/.env.local (see .env.example). Falls back to the local backend.
export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

async function readError(res: Response): Promise<string> {
  try {
    const body = await res.json();
    return typeof body.detail === "string" ? body.detail : `Request failed (${res.status})`;
  } catch {
    return `Request failed (${res.status})`;
  }
}

export async function startAnalysis(repoUrl: string, maxCommits: number, includeMood: boolean): Promise<string> {
  const res = await fetch(`${API_URL}/api/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ repo_url: repoUrl, max_commits: maxCommits, include_mood: includeMood }),
  });
  if (!res.ok) throw new Error(await readError(res));
  const data: { job_id: string } = await res.json();
  return data.job_id;
}

/** Poll a job until it finishes. Calls onProgress on every update. */
export async function waitForJob(
  jobId: string,
  onProgress: (job: JobStatus) => void,
  signal: AbortSignal,
): Promise<AnalysisResult> {
  let delay = 600;
  while (!signal.aborted) {
    const res = await fetch(`${API_URL}/api/jobs/${jobId}`, { signal });
    if (!res.ok) throw new Error(await readError(res));
    const job: JobStatus = await res.json();
    onProgress(job);
    if (job.status === "done" && job.result) return job.result;
    if (job.status === "error") throw new Error(job.error ?? "Analysis failed.");
    await new Promise((r) => setTimeout(r, delay));
    delay = Math.min(delay * 1.3, 2500);
  }
  throw new DOMException("Aborted", "AbortError");
}
