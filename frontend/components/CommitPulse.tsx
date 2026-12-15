"use client";

import { useMemo, useRef, useState } from "react";
import { AlertCircle, ArrowRight, Disc, Minus, Play, Plus, Square } from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Skeleton } from "./ui/skeleton";
import VinylVisualizer from "./VinylVisualizer";
import PosterExport from "./PosterExport";
import PredictionsPanel from "./PredictionsPanel";
import { useGitSynth } from "./useGitSynth";
import { startAnalysis, waitForJob } from "@/lib/api";
import { RISK_COLORS, TYPE_COLORS, type AnalysisResult, type Commit } from "@/lib/types";

const COMMIT_LIMITS = [200, 500, 1000];

export default function CommitPulse() {
  const [repoUrl, setRepoUrl] = useState("");
  const [maxCommits, setMaxCommits] = useState(500);
  const [includeMood, setIncludeMood] = useState(false);
  const [loading, setLoading] = useState(false);
  const [stage, setStage] = useState("");
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState("");
  const [data, setData] = useState<AnalysisResult | null>(null);
  const [activeSha, setActiveSha] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const { configure, playCommit, playSymphony, stop } = useGitSynth();

  // The record shows at most the newest 150 commits so grooves stay visible.
  const vinylCommits = useMemo(() => data?.commits.slice(-150) ?? [], [data]);
  const newestFirst = useMemo(() => (data ? [...data.commits].reverse() : []), [data]);

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!repoUrl.trim()) return;
    abortRef.current?.abort();
    const abort = new AbortController();
    abortRef.current = abort;
    stop();
    setPlaying(false);
    setLoading(true);
    setError("");
    setData(null);
    setActiveSha(null);
    setStage("starting");
    setProgress(0);

    try {
      const jobId = await startAnalysis(repoUrl.trim(), maxCommits, includeMood);
      const result = await waitForJob(jobId, (job) => {
        setStage(job.stage);
        setProgress(job.progress);
      }, abort.signal);
      configure(result.repo.key, result.authors);
      setData(result);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      const msg = err instanceof Error ? err.message : "Something went wrong.";
      setError(msg === "Failed to fetch" ? "Can't reach the backend. Is it running on the API URL in .env.local?" : msg);
    } finally {
      if (abortRef.current === abort) setLoading(false);
    }
  };

  const selectCommit = (c: Commit) => {
    setActiveSha(c.sha);
    playCommit(c);
  };

  const toggleSymphony = () => {
    if (!data) return;
    if (playing) {
      stop();
      setPlaying(false);
      setActiveSha(null);
      return;
    }
    setPlaying(true);
    playSymphony(vinylCommits, (sha) => {
      setActiveSha(sha);
      if (sha === null) setPlaying(false);
    });
  };

  return (
    <div className="max-w-6xl mx-auto px-4 py-12">
      <header className="text-center mb-10 space-y-4">
        <h1 className="text-5xl font-black tracking-tight bg-gradient-to-r from-zinc-100 via-zinc-200 to-zinc-500 bg-clip-text text-transparent">
          CommitPulse
        </h1>
        <p className="text-zinc-400 text-lg max-w-xl mx-auto">
          Hear a repository&apos;s history — and see which commits are most likely to have introduced bugs.
        </p>
      </header>

      <form onSubmit={handleAnalyze} className="max-w-2xl mx-auto mb-10 space-y-3">
        <div className="flex gap-3">
          <Input
            placeholder="https://github.com/owner/repo"
            value={repoUrl}
            onChange={(e) => setRepoUrl(e.target.value)}
            className="bg-zinc-900 border-zinc-800 text-zinc-100 placeholder:text-zinc-600 h-12"
            aria-label="GitHub repository URL"
            required
          />
          <Button type="submit" disabled={loading} className="bg-emerald-600 hover:bg-emerald-500 text-zinc-950 font-bold h-12 px-6 gap-2 shrink-0">
            {loading ? "Analyzing…" : "Analyze"} <ArrowRight className="w-4 h-4" />
          </Button>
        </div>
        <div className="flex flex-wrap items-center gap-4 text-xs text-zinc-400">
          <label className="flex items-center gap-2">
            Commits
            <select
              value={maxCommits}
              onChange={(e) => setMaxCommits(Number(e.target.value))}
              className="bg-zinc-900 border border-zinc-800 rounded px-2 py-1 text-zinc-200"
            >
              {COMMIT_LIMITS.map((n) => <option key={n} value={n}>newest {n}</option>)}
            </select>
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={includeMood} onChange={(e) => setIncludeMood(e.target.checked)} />
            Gemini mood labels (needs API key on the backend)
          </label>
        </div>
      </form>

      {error && (
        <div className="flex items-center gap-3 p-4 max-w-2xl mx-auto bg-red-950/30 border border-red-900 text-red-400 rounded-xl mb-8">
          <AlertCircle className="w-5 h-5 shrink-0" />
          <p className="text-sm font-medium">{error}</p>
        </div>
      )}

      {loading && (
        <div className="max-w-2xl mx-auto space-y-4">
          <div>
            <div className="flex justify-between text-xs font-mono text-zinc-500 mb-1">
              <span>{stage}</span>
              <span>{Math.round(progress * 100)}%</span>
            </div>
            <div className="h-1.5 rounded-full bg-zinc-800 overflow-hidden">
              <div className="h-full bg-emerald-500 transition-all" style={{ width: `${progress * 100}%` }} />
            </div>
          </div>
          {[...Array(3)].map((_, i) => <Skeleton key={i} className="h-16 w-full bg-zinc-900" />)}
        </div>
      )}

      {data && !loading && (
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-8 items-start">
          <div className="lg:col-span-2 lg:sticky lg:top-6 space-y-4">
            <VinylVisualizer commits={vinylCommits} activeSha={activeSha} spinning={playing} onSelectCommit={selectCommit} />
            <div className="p-4 rounded-xl border border-zinc-800/80 bg-zinc-900/20 flex items-center justify-between gap-3">
              <div className="flex items-center gap-2 text-xs text-zinc-400 font-mono min-w-0">
                <Disc className={`w-4 h-4 shrink-0 text-emerald-400 ${playing ? "animate-spin" : ""}`} />
                <span className="truncate">
                  Key: {data.repo.key.root.replace("s", "♯")} {data.repo.key.mode.replace("_", " ")} · {data.repo.key.character}
                </span>
              </div>
              <Button onClick={toggleSymphony} className="bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-bold px-4 text-xs gap-1.5 shrink-0">
                {playing ? <><Square className="w-3 h-3 fill-zinc-950" /> Stop</> : <><Play className="w-3 h-3 fill-zinc-950" /> Play symphony</>}
              </Button>
            </div>
            <PosterExport data={data} />
          </div>

          <div className="lg:col-span-3 space-y-6">
            <p className="text-xs font-mono text-zinc-500">
              {data.repo.owner}/{data.repo.name} · analyzed {data.repo.analyzed_commits} of {data.repo.total_commits} commits
            </p>

            <PredictionsPanel data={data} onSelectCommit={selectCommit} />

            <section className="rounded-xl border border-zinc-800/80 bg-zinc-900/30 p-4">
              <h2 className="text-[10px] font-mono font-bold tracking-widest text-zinc-500 uppercase mb-3">The band</h2>
              <div className="space-y-2.5">
                {data.authors.slice(0, 8).map((a) => (
                  <div key={a.id} className="flex justify-between items-center border-b border-zinc-900 pb-2 last:border-0">
                    <div>
                      <p className="font-semibold text-zinc-200 text-xs">{a.name}</p>
                      <p className="text-[11px] text-emerald-400 font-mono">{a.archetype} · {a.instrument.replace("_", " ")}</p>
                    </div>
                    <p className="text-[10px] text-zinc-500 font-mono text-right">
                      {a.commits} commits · {Math.round(a.share * 100)}%<br />
                      off-hours {Math.round(a.offhours_ratio * 100)}%
                    </p>
                  </div>
                ))}
              </div>
            </section>

            <section className="space-y-3">
              <h2 className="text-[10px] font-mono font-bold tracking-widest text-zinc-500 uppercase px-1">
                Tracklist — newest first ({newestFirst.length})
              </h2>
              <div className="space-y-2 max-h-[560px] overflow-auto pr-1">
                {newestFirst.map((c) => {
                  const active = activeSha === c.sha;
                  return (
                    <button
                      key={c.sha}
                      onClick={() => selectCommit(c)}
                      className={`w-full text-left rounded-xl border p-3 transition-colors ${
                        active ? "border-emerald-500 bg-emerald-950/10" : "border-zinc-800/60 bg-zinc-900 hover:border-zinc-700"
                      }`}
                    >
                      <div className="flex flex-wrap items-center gap-2 text-[10px] font-mono">
                        <span className="px-1.5 py-0.5 rounded bg-zinc-800 text-zinc-400">{c.short_sha}</span>
                        <span className="font-bold text-zinc-200 text-xs font-sans">{c.author_name}</span>
                        <span className="px-1.5 py-0.5 rounded" style={{ color: TYPE_COLORS[c.commit_type] ?? TYPE_COLORS.other, background: "#18181b" }}>
                          {c.commit_type}
                        </span>
                        <span className="px-1.5 py-0.5 rounded" style={{ color: RISK_COLORS[c.risk.level], background: "#18181b" }}>
                          risk {Math.round(c.risk.score * 100)}%
                        </span>
                        {c.offhours && <span className="px-1.5 py-0.5 rounded bg-indigo-950/50 text-indigo-300">🌙 {c.hour_local}:00 local</span>}
                        {c.mood && <span className="px-1.5 py-0.5 rounded bg-amber-950/40 text-amber-300">{c.mood}</span>}
                      </div>
                      <div className="mt-1.5 flex items-start justify-between gap-3">
                        <p className="text-sm text-zinc-300">{c.message}</p>
                        <div className="font-mono text-[11px] shrink-0 text-right">
                          <span className="flex items-center text-emerald-500 gap-0.5 justify-end"><Plus className="w-3 h-3" />{c.additions}</span>
                          <span className="flex items-center text-red-500 gap-0.5 justify-end"><Minus className="w-3 h-3" />{c.deletions}</span>
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
