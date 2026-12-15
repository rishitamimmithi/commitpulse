"use client";

import { RISK_COLORS, TYPE_COLORS, type AnalysisResult, type Commit } from "@/lib/types";

interface Props {
  data: AnalysisResult;
  onSelectCommit: (c: Commit) => void;
}

const pct = (x: number) => `${Math.round(x * 100)}%`;

export default function PredictionsPanel({ data, onSelectCommit }: Props) {
  const { models, forecast, type_breakdown } = data;
  const risky = data.commits
    .filter((c) => !c.is_merge && !c.is_bot)
    .sort((a, b) => b.risk.score - a.risk.score)
    .slice(0, 6);

  const totalTyped = Object.values(type_breakdown).reduce((a, b) => a + b, 0) || 1;
  const types = Object.entries(type_breakdown).sort((a, b) => b[1] - a[1]);

  const hist = forecast.weekly_history.slice(-16);
  const bars = [
    ...hist.map((w) => ({ label: w.week, value: w.commits, future: false })),
    ...forecast.next_weeks.map((w) => ({ label: w.week, value: w.expected, future: true })),
  ];
  const maxBar = Math.max(1, ...bars.map((b) => b.value));

  return (
    <section className="rounded-xl border border-zinc-800/80 bg-zinc-900/30 p-4 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[10px] font-mono font-bold tracking-widest text-zinc-500 uppercase">
          Predictions
        </h2>
        <span
          className={`text-[10px] font-mono px-2 py-0.5 rounded border ${
            models.risk_trained
              ? "border-emerald-800 text-emerald-400 bg-emerald-950/30"
              : "border-amber-800 text-amber-400 bg-amber-950/30"
          }`}
          title={
            models.risk_trained
              ? Object.entries(models.risk_metrics).map(([k, v]) => `${k}: ${v}`).join("\n")
              : "No trained model found — run ml/train_risk.py"
          }
        >
          {models.risk_trained
            ? `risk model: ${models.risk_model} · PR-AUC ${models.risk_metrics.pr_auc ?? "?"}`
            : "risk model: heuristic (not trained yet)"}
        </span>
      </div>

      {/* Riskiest commits */}
      <div className="space-y-2">
        <h3 className="text-xs font-semibold text-zinc-300">Riskiest commits</h3>
        {risky.map((c) => (
          <button
            key={c.sha}
            onClick={() => onSelectCommit(c)}
            className="w-full text-left rounded-lg border border-zinc-800 bg-zinc-950/60 p-2.5 hover:border-zinc-700 transition-colors"
          >
            <div className="flex items-center gap-2">
              <span className="font-mono text-[11px] font-bold" style={{ color: RISK_COLORS[c.risk.level] }}>
                {pct(c.risk.score)}
              </span>
              <span className="font-mono text-[10px] text-zinc-500">{c.short_sha}</span>
              <span className="text-xs text-zinc-300 truncate">{c.message}</span>
            </div>
            {c.risk.reasons.length > 0 && (
              <p className="mt-1 text-[11px] text-zinc-500">{c.risk.reasons.join(" · ")}</p>
            )}
          </button>
        ))}
      </div>

      {/* Commit types */}
      <div className="space-y-2">
        <h3 className="text-xs font-semibold text-zinc-300">
          What kind of work <span className="font-normal text-zinc-500">({models.commit_type_model})</span>
        </h3>
        <div className="flex h-3 w-full overflow-hidden rounded-full bg-zinc-800">
          {types.map(([t, n]) => (
            <div key={t} title={`${t}: ${n}`} style={{ width: pct(n / totalTyped), background: TYPE_COLORS[t] ?? TYPE_COLORS.other }} />
          ))}
        </div>
        <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-zinc-400 font-mono">
          {types.map(([t, n]) => (
            <span key={t}>
              <span style={{ color: TYPE_COLORS[t] ?? TYPE_COLORS.other }}>●</span> {t} {pct(n / totalTyped)}
            </span>
          ))}
        </div>
      </div>

      {/* Forecast */}
      <div className="space-y-2">
        <h3 className="text-xs font-semibold text-zinc-300">
          Activity forecast <span className="font-normal text-zinc-500">(next 4 weeks, striped)</span>
        </h3>
        <div className="flex items-end gap-[3px] h-20">
          {bars.map((b) => (
            <div
              key={b.label + (b.future ? "f" : "")}
              title={`${b.label}: ${b.future ? "~" + b.value.toFixed(1) + " expected" : b.value + " commits"}`}
              className={`flex-1 rounded-t ${b.future ? "bg-emerald-500/40 border border-dashed border-emerald-400" : "bg-zinc-600"}`}
              style={{ height: `${Math.max(3, (b.value / maxBar) * 100)}%` }}
            />
          ))}
        </div>
        <div className="grid grid-cols-2 gap-2 text-center">
          <div className="rounded-lg bg-zinc-950/60 border border-zinc-800 p-2">
            <p className="text-[10px] uppercase text-zinc-500">Chance of no commits next month</p>
            <p className="text-lg font-bold text-zinc-100">{pct(forecast.dormancy_risk)}</p>
          </div>
          <div className="rounded-lg bg-zinc-950/60 border border-zinc-800 p-2">
            <p className="text-[10px] uppercase text-zinc-500">Bus factor</p>
            <p className="text-lg font-bold text-zinc-100">{data.bus_factor}</p>
          </div>
        </div>
      </div>
    </section>
  );
}
