"use client";

import { useEffect, useRef } from "react";
import { TYPE_COLORS, type Commit } from "@/lib/types";

interface Props {
  commits: Commit[]; // oldest → newest; oldest is the outer groove
  activeSha: string | null;
  spinning: boolean;
  onSelectCommit: (commit: Commit) => void;
}

const SIZE = 340; // CSS pixels
const MIN_R = 42; // label radius

export default function VinylVisualizer({ commits, activeSha, spinning, onSelectCommit }: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  // Animation state lives in refs, not React state — no re-render every frame.
  const angleRef = useRef(0);
  const propsRef = useRef({ commits, activeSha, spinning });
  useEffect(() => {
    propsRef.current = { commits, activeSha, spinning };
  }, [commits, activeSha, spinning]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = SIZE * dpr;
    canvas.height = SIZE * dpr;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let frame = 0;
    const draw = () => {
      const { commits, activeSha, spinning } = propsRef.current;
      if (spinning) angleRef.current = (angleRef.current + 0.012) % (Math.PI * 2);
      const c = SIZE / 2;
      const maxR = c - 18;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, SIZE, SIZE);

      ctx.save();
      ctx.translate(c, c);
      ctx.rotate(angleRef.current);

      ctx.beginPath();
      ctx.arc(0, 0, maxR, 0, Math.PI * 2);
      ctx.fillStyle = "#09090b";
      ctx.fill();
      ctx.strokeStyle = "#27272a";
      ctx.lineWidth = 2;
      ctx.stroke();

      const n = Math.max(1, commits.length);
      const step = (maxR - MIN_R) / n;
      commits.forEach((commit, i) => {
        const r = maxR - (i + 0.5) * step;
        const active = commit.sha === activeSha;
        const color = TYPE_COLORS[commit.commit_type] ?? TYPE_COLORS.other;
        ctx.beginPath();
        ctx.arc(0, 0, r, 0, Math.PI * 2);
        ctx.strokeStyle = active ? color : `${color}40`;
        ctx.lineWidth = active ? Math.max(3, step) : Math.max(0.6, step * 0.7);
        if (active) {
          ctx.shadowBlur = 16;
          ctx.shadowColor = color;
        }
        ctx.stroke();
        ctx.shadowBlur = 0;
        if (commit.risk.level === "high") {
          // a red marker on high-risk grooves — it spins with the record
          const a = (i * 2.399) % (Math.PI * 2); // golden angle spreads markers out
          ctx.beginPath();
          ctx.arc(Math.cos(a) * r, Math.sin(a) * r, Math.max(1.6, step * 0.6), 0, Math.PI * 2);
          ctx.fillStyle = "#ef4444";
          ctx.fill();
        }
      });

      ctx.beginPath();
      ctx.arc(0, 0, MIN_R, 0, Math.PI * 2);
      ctx.fillStyle = "#1e1b4b";
      ctx.fill();
      ctx.strokeStyle = "#4338ca";
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(0, 0, 5, 0, Math.PI * 2);
      ctx.fillStyle = "#a1a1aa";
      ctx.fill();
      ctx.restore();

      // tone arm: rests outside when idle, moves to the active groove when playing
      const idx = commits.findIndex((x) => x.sha === activeSha);
      const target = idx >= 0 ? maxR - (idx + 0.5) * step : maxR + 8;
      ctx.strokeStyle = "#a1a1aa";
      ctx.lineWidth = 4;
      ctx.lineCap = "round";
      ctx.fillStyle = "#3f3f46";
      ctx.fillRect(SIZE - 36, 14, 20, 20);
      ctx.beginPath();
      ctx.moveTo(SIZE - 26, 24);
      ctx.lineTo(c + target * Math.cos(-Math.PI / 4), c + target * Math.sin(-Math.PI / 4));
      ctx.stroke();

      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, []);

  const handleClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (commits.length === 0) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const scale = SIZE / rect.width; // canvas may be shown smaller on phones
    const x = (e.clientX - rect.left) * scale - SIZE / 2;
    const y = (e.clientY - rect.top) * scale - SIZE / 2;
    const r = Math.hypot(x, y);
    const maxR = SIZE / 2 - 18;
    if (r < MIN_R || r > maxR) return;
    const step = (maxR - MIN_R) / commits.length;
    const idx = Math.min(commits.length - 1, Math.max(0, Math.floor((maxR - r) / step)));
    onSelectCommit(commits[idx]);
  };

  return (
    <div className="flex flex-col items-center p-4 bg-zinc-950 rounded-2xl border border-zinc-900 shadow-2xl">
      <canvas
        ref={canvasRef}
        onClick={handleClick}
        style={{ width: SIZE, height: SIZE, maxWidth: "100%", aspectRatio: "1 / 1" }}
        className="cursor-pointer h-auto"
        aria-label="Vinyl record: each groove is a commit, outer = oldest. Click a groove to play it."
      />
      <div className="mt-4 flex flex-wrap justify-center gap-x-3 gap-y-1 text-[10px] font-mono text-zinc-500">
        {["feat", "fix", "refactor", "docs", "test", "chore"].map((t) => (
          <span key={t} className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-full" style={{ background: TYPE_COLORS[t] }} />
            {t}
          </span>
        ))}
        <span className="flex items-center gap-1">
          <span className="w-2 h-2 rounded-full bg-red-500 ring-1 ring-red-300" /> high risk
        </span>
      </div>
    </div>
  );
}
