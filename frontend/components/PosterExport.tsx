"use client";

import { Download } from "lucide-react";
import { Button } from "./ui/button";
import type { AnalysisResult } from "@/lib/types";

function fit(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string {
  if (ctx.measureText(text).width <= maxWidth) return text;
  let t = text;
  while (t.length > 1 && ctx.measureText(t + "…").width > maxWidth) t = t.slice(0, -1);
  return t + "…";
}

export default function PosterExport({ data }: { data: AnalysisResult }) {
  const download = () => {
    const W = 1200, H = 1700, S = 2; // drawn at 2× for a sharp print
    const canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.scale(S, S);
    const w = W / S;

    ctx.fillStyle = "#f6f5f0";
    ctx.fillRect(0, 0, w, H / S);
    ctx.strokeStyle = "#111";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(20, 20, w - 40, H / S - 40);

    const name = data.repo.name.toUpperCase();
    ctx.fillStyle = "#111";
    ctx.font = "900 44px Helvetica, Arial, sans-serif";
    ctx.fillText(fit(ctx, name, w - 90), 45, 90);
    ctx.font = "bold 12px monospace";
    ctx.fillStyle = "#e53e3e";
    ctx.fillText(`IN ${data.repo.key.root.replace("s", "♯")} ${data.repo.key.mode.replace("_", " ").toUpperCase()} // ${data.repo.analyzed_commits} COMMITS`, 45, 125);
    ctx.fillStyle = "#111";
    ctx.fillRect(45, 145, w - 90, 6);

    ctx.font = "800 20px Helvetica, Arial, sans-serif";
    ctx.fillText("HEADLINERS", 45, 195);
    let y = 235;
    data.authors.slice(0, 5).forEach((a) => {
      ctx.strokeStyle = "rgba(17,17,17,0.15)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(45, y + 6);
      ctx.lineTo(w - 45, y + 6);
      ctx.stroke();
      ctx.fillStyle = "#111";
      ctx.font = "bold 16px Helvetica, Arial, sans-serif";
      ctx.fillText(fit(ctx, a.name.toUpperCase(), 300), 45, y);
      ctx.fillStyle = "#4a5568";
      ctx.font = "italic 14px Georgia, serif";
      ctx.fillText(`${a.archetype} — ${a.instrument.replace("_", " ")}`, w - 260, y);
      y += 40;
    });

    // groove art: one ring per commit, coloured by risk
    const cx = w / 2, cy = 510;
    const ring = data.commits.slice(-60);
    ring.forEach((c, i) => {
      ctx.beginPath();
      ctx.arc(cx, cy, 30 + i * 2.4, 0, Math.PI * 2);
      ctx.strokeStyle = c.risk.level === "high" ? "rgba(229,62,62,0.7)" : "rgba(17,17,17,0.12)";
      ctx.lineWidth = 1;
      ctx.stroke();
    });
    ctx.fillStyle = "#e53e3e";
    ctx.beginPath();
    ctx.arc(cx, cy, 12, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = "#111";
    ctx.font = "800 18px Helvetica, Arial, sans-serif";
    ctx.fillText("SETLIST — LATEST COMMITS", 45, 690);
    ctx.fillRect(45, 702, w - 90, 2);
    let ty = 735;
    data.commits.slice(-4).reverse().forEach((c, i) => {
      ctx.fillStyle = "#2d3748";
      ctx.font = "bold 12px monospace";
      ctx.fillText(fit(ctx, `${String(i + 1).padStart(2, "0")}  ${c.message.toUpperCase()}`, w - 200), 45, ty);
      ctx.fillStyle = "#e53e3e";
      ctx.font = "900 11px Helvetica, Arial, sans-serif";
      ctx.fillText(c.commit_type.toUpperCase(), w - 120, ty);
      ty += 24;
    });

    ctx.fillStyle = "#a0aec0";
    ctx.font = "10px monospace";
    ctx.fillText(`COMMITPULSE // ${data.repo.owner}/${data.repo.name} // ${new Date().getFullYear()}`, 45, H / S - 38);

    const link = document.createElement("a");
    link.download = `${data.repo.name.toLowerCase()}-commitpulse-poster.png`;
    link.href = canvas.toDataURL("image/png");
    link.click();
  };

  return (
    <div className="p-4 bg-zinc-900 border border-zinc-800/80 rounded-xl space-y-3">
      <div>
        <h4 className="text-xs font-mono font-bold tracking-wider text-zinc-400 uppercase">Tour poster</h4>
        <p className="text-xs text-zinc-500 mt-1">Download a printable poster of this repository.</p>
      </div>
      <Button onClick={download} className="w-full bg-zinc-100 hover:bg-zinc-200 text-zinc-950 text-xs font-bold gap-2 h-10">
        <Download className="w-3.5 h-3.5" /> Download poster
      </Button>
    </div>
  );
}
