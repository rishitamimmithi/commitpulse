"use client";

// Generative audio for commits, built directly on the Web Audio API (no libraries).
//
//   repo key (root + mode)  → which scale every note comes from
//   commit type             → which scale degree (feat = bright 5th, fix = tense 2nd, ...)
//   author instrument       → waveform, filter, envelope (timbre)
//   complexity              → volume and chord size
//   risk                    → dissonance: a high-risk commit gets a clashing semitone
//   off-hours commit        → an octave lower
//   real time between commits → gap between notes in the symphony

import { useCallback, useEffect, useRef } from "react";
import type { Author, Commit, RepoKey } from "@/lib/types";

const CHROMATIC = ["C", "Cs", "D", "Ds", "E", "F", "Fs", "G", "Gs", "A", "As", "B"];
const A4 = 440;

const SCALES: Record<string, number[]> = {
  major: [0, 2, 4, 5, 7, 9, 11],
  minor: [0, 2, 3, 5, 7, 8, 10],
  pentatonic: [0, 2, 4, 7, 9],
  phrygian: [0, 1, 3, 5, 7, 8, 10],
  dorian: [0, 2, 3, 5, 7, 9, 10],
  harmonic_minor: [0, 2, 3, 5, 7, 8, 11],
};

// Scale degree (0-based) per commit type
const TYPE_DEGREE: Record<string, number> = {
  feat: 4, fix: 1, refactor: 2, docs: 5, test: 3, perf: 6, chore: 0, style: 5, merge: 0, other: 0,
};

interface Voice {
  waveform: OscillatorType;
  filterType: BiquadFilterType;
  filterFreq: number;
  attack: number;
  decay: number;
  reverb: number;
  detune: number;
}

const INSTRUMENTS: Record<string, Voice> = {
  electric_guitar: { waveform: "sawtooth", filterType: "bandpass", filterFreq: 1400, attack: 0.01, decay: 0.45, reverb: 0.15, detune: 8 },
  cello: { waveform: "triangle", filterType: "lowpass", filterFreq: 700, attack: 0.09, decay: 1.4, reverb: 0.45, detune: 2 },
  snare: { waveform: "square", filterType: "highpass", filterFreq: 900, attack: 0.005, decay: 0.25, reverb: 0.2, detune: 0 },
  synth: { waveform: "square", filterType: "lowpass", filterFreq: 1800, attack: 0.03, decay: 0.8, reverb: 0.3, detune: 5 },
  piano: { waveform: "triangle", filterType: "lowpass", filterFreq: 2600, attack: 0.005, decay: 1.0, reverb: 0.3, detune: 0 },
  drums: { waveform: "sine", filterType: "lowpass", filterFreq: 2000, attack: 0.02, decay: 0.6, reverb: 0.2, detune: 0 },
};
const DEFAULT_VOICE = INSTRUMENTS.drums;

function midiToFreq(midi: number) {
  return A4 * Math.pow(2, (midi - 69) / 12);
}

/** MIDI number for a scale degree in a key, in a given octave (degrees wrap upward). */
function scaleNote(key: RepoKey, degree: number, octave: number): number {
  const intervals = SCALES[key.mode] ?? SCALES.minor;
  const root = Math.max(0, CHROMATIC.indexOf(key.root));
  const wraps = Math.floor(degree / intervals.length);
  const step = intervals[degree % intervals.length];
  return 12 * (octave + 1) + root + step + 12 * wraps;
}

function octaveFor(c: Commit): number {
  if (c.offhours) return 3;
  if (c.hour_local >= 6 && c.hour_local < 12) return 5;
  return 4;
}

function chordFor(c: Commit): number[] {
  if (c.is_merge) return [0, 7];
  if (c.additions < 5 && c.deletions > 50) return [0, 3, 6]; // mostly deletion → diminished
  if (c.complexity_score > 0.9) return [0, 7, 12];            // biggest commits → power chord
  if (c.complexity_score > 0.7) return [0, c.commit_type === "fix" ? 3 : 4, 7];
  return [0];
}

/** Seconds between notes, from the real time between commits. */
function gapFor(c: Commit): number {
  const h = c.interval_hours ?? 24;
  if (h < 1) return 0.28;
  if (h < 6) return 0.4;
  if (h < 24) return 0.55;
  if (h < 72) return 0.75;
  return 1.1;
}

function makeImpulse(ctx: AudioContext, seconds = 1.8, decay = 2.2): AudioBuffer {
  const len = Math.floor(ctx.sampleRate * seconds);
  const buf = ctx.createBuffer(2, len, ctx.sampleRate);
  for (let ch = 0; ch < 2; ch++) {
    const d = buf.getChannelData(ch);
    for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, decay);
  }
  return buf;
}

interface Engine {
  ctx: AudioContext;
  master: GainNode;
  reverbIn: GainNode;
}

export function useGitSynth() {
  const engineRef = useRef<Engine | null>(null);
  const keyRef = useRef<RepoKey>({ root: "A", mode: "minor", character: "neutral" });
  const voicesRef = useRef<Map<string, Voice>>(new Map());
  const timersRef = useRef<number[]>([]);
  const sourcesRef = useRef<OscillatorNode[]>([]);

  const engine = useCallback((): Engine => {
    if (!engineRef.current) {
      const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = new Ctx();
      const master = ctx.createGain();
      master.gain.value = 0.8;
      const compressor = ctx.createDynamicsCompressor();
      master.connect(compressor).connect(ctx.destination);
      // ONE shared reverb for every note (building one per note was very slow)
      const convolver = ctx.createConvolver();
      convolver.buffer = makeImpulse(ctx);
      const reverbIn = ctx.createGain();
      reverbIn.connect(convolver).connect(master);
      engineRef.current = { ctx, master, reverbIn };
    }
    const e = engineRef.current;
    if (e.ctx.state === "suspended") void e.ctx.resume();
    return e;
  }, []);

  const configure = useCallback((key: RepoKey, authors: Author[]) => {
    keyRef.current = key;
    voicesRef.current = new Map(authors.map((a) => [a.id, INSTRUMENTS[a.instrument] ?? DEFAULT_VOICE]));
  }, []);

  const playNote = useCallback((freq: number, voice: Voice, volume: number, t: number, e: Engine, out: AudioNode) => {
    const { ctx } = e;
    const osc = ctx.createOscillator();
    const filter = ctx.createBiquadFilter();
    const amp = ctx.createGain();
    const send = ctx.createGain();

    osc.type = voice.waveform;
    osc.frequency.setValueAtTime(freq, t);
    osc.detune.setValueAtTime(voice.detune, t);
    filter.type = voice.filterType;
    filter.frequency.setValueAtTime(voice.filterFreq, t);

    amp.gain.setValueAtTime(0, t);
    amp.gain.linearRampToValueAtTime(volume, t + voice.attack);
    amp.gain.exponentialRampToValueAtTime(0.0001, t + voice.decay);
    send.gain.value = voice.reverb;

    osc.connect(filter).connect(amp);
    amp.connect(out);
    amp.connect(send).connect(e.reverbIn);

    osc.start(t);
    osc.stop(t + voice.decay + 0.05);
    sourcesRef.current.push(osc);
    osc.onended = () => {
      sourcesRef.current = sourcesRef.current.filter((s) => s !== osc);
    };
  }, []);

  const scheduleCommit = useCallback((c: Commit, t: number, e: Engine, out: AudioNode) => {
    const key = keyRef.current;
    const degree = TYPE_DEGREE[c.commit_type] ?? 0;
    const root = scaleNote(key, degree, octaveFor(c));
    const voice = voicesRef.current.get(c.author_id) ?? DEFAULT_VOICE;
    const volume = Math.min(0.22, 0.05 + c.complexity_score * 0.15);

    chordFor(c).forEach((semi, i) => {
      playNote(midiToFreq(root + semi), voice, i === 0 ? volume : volume * 0.6, t, e, out);
    });
    if (c.risk.level === "high") {
      // a quiet minor-second clash: the commit "sounds risky"
      playNote(midiToFreq(root + 1), voice, volume * 0.35, t + 0.04, e, out);
    }
  }, [playNote]);

  const stop = useCallback(() => {
    timersRef.current.forEach((id) => window.clearTimeout(id));
    timersRef.current = [];
    const e = engineRef.current;
    sourcesRef.current.forEach((s) => {
      try { s.stop(e ? e.ctx.currentTime : 0); } catch { /* already stopped */ }
    });
    sourcesRef.current = [];
  }, []);

  const playCommit = useCallback((c: Commit) => {
    const e = engine();
    scheduleCommit(c, e.ctx.currentTime + 0.01, e, e.master);
  }, [engine, scheduleCommit]);

  /** Play the whole timeline. Returns total duration in seconds. */
  const playSymphony = useCallback((commits: Commit[], onCommit: (sha: string | null) => void): number => {
    stop();
    const e = engine();
    const { ctx } = e;
    const start = ctx.currentTime + 0.15;

    // Climax = the commit with the highest risk × complexity; swell the volume around it.
    let climax = 0;
    commits.forEach((c, i) => {
      if (c.risk.score * (0.5 + c.complexity_score) > commits[climax].risk.score * (0.5 + commits[climax].complexity_score)) climax = i;
    });
    const bus = ctx.createGain();
    bus.connect(e.master);
    bus.gain.setValueAtTime(0.7, start);

    let t = start;
    commits.forEach((c, i) => {
      if (i > 0 && (c.interval_hours ?? 0) > 72) {
        // long silence in the repo → a soft low drone
        const drone = scaleNote(keyRef.current, 0, 2);
        playNote(midiToFreq(drone), { ...DEFAULT_VOICE, attack: 0.3, decay: 1.4, reverb: 0.6 }, 0.06, t, e, bus);
        t += 0.6;
      }
      if (i === climax) {
        bus.gain.setValueAtTime(0.7, Math.max(start, t - 1.5));
        bus.gain.linearRampToValueAtTime(1.0, t);
        bus.gain.linearRampToValueAtTime(0.7, t + 2);
      }
      scheduleCommit(c, t, e, bus);
      const delayMs = (t - ctx.currentTime) * 1000;
      timersRef.current.push(window.setTimeout(() => onCommit(c.sha), delayMs));
      t += gapFor(c);
    });

    // Resolve on the tonic chord so the piece ends instead of just stopping.
    const tonic = scaleNote(keyRef.current, 0, 4);
    const third = keyRef.current.mode === "major" || keyRef.current.mode === "pentatonic" ? 4 : 3;
    const pad: Voice = { waveform: "sine", filterType: "lowpass", filterFreq: 1200, attack: 0.15, decay: 2.8, reverb: 0.6, detune: 0 };
    [0, third, 7].forEach((s) => playNote(midiToFreq(tonic + s), pad, 0.1, t + 0.3, e, bus));
    timersRef.current.push(window.setTimeout(() => onCommit(null), (t + 3 - ctx.currentTime) * 1000));
    return t + 3 - start;
  }, [engine, playNote, scheduleCommit, stop]);

  useEffect(() => () => {
    stop();
    void engineRef.current?.ctx.close();
    engineRef.current = null;
  }, [stop]);

  return { configure, playCommit, playSymphony, stop };
}
