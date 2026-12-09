// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

// Small WebAudio synth. No asset files, no network, no autoplay before a gesture.
type SoundKind = "click" | "send" | "ok" | "error" | "toggle";

const KEY = "newhuman.sound";
let enabled = true;
try {
  const saved = localStorage.getItem(KEY);
  if (saved === "0" || saved === "1") enabled = saved === "1";
} catch { /* private mode */ }

let ctx: AudioContext | null = null;
let lastAt = 0;

function audio(): AudioContext | null {
  if (typeof window === "undefined") return null;
  const Ctor = window.AudioContext || (window as any).webkitAudioContext;
  if (!Ctor) return null;
  if (!ctx) ctx = new Ctor();
  if (ctx.state === "suspended") void ctx.resume();
  return ctx;
}

export function isSoundEnabled(): boolean {
  return enabled;
}

export function setSoundEnabled(on: boolean): void {
  enabled = on;
  try { localStorage.setItem(KEY, on ? "1" : "0"); } catch { /* ignore */ }
  if (on) sound("toggle");
}

export function unlockAudio(): void {
  audio();
}

function blip(ac: AudioContext, at: number, freq: number, dur: number, gainValue: number, type: OscillatorType): void {
  const osc = ac.createOscillator();
  const gain = ac.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, at);
  gain.gain.setValueAtTime(0.0001, at);
  gain.gain.exponentialRampToValueAtTime(gainValue, at + 0.006);
  gain.gain.exponentialRampToValueAtTime(0.0001, at + dur);
  osc.connect(gain).connect(ac.destination);
  osc.start(at);
  osc.stop(at + dur + 0.02);
}

export function sound(kind: SoundKind = "click"): void {
  if (!enabled) return;
  const ac = audio();
  if (!ac) return;
  const now = ac.currentTime;
  // Avoid machine-gun clicks when a whole panel re-renders or the user double taps.
  if (kind === "click" && now - lastAt < 0.035) return;
  lastAt = now;

  if (kind === "click") {
    blip(ac, now, 1320, 0.028, 0.018, "square");
  } else if (kind === "send") {
    blip(ac, now, 740, 0.05, 0.022, "square");
    blip(ac, now + 0.055, 1180, 0.06, 0.02, "square");
  } else if (kind === "ok") {
    blip(ac, now, 660, 0.045, 0.02, "triangle");
    blip(ac, now + 0.06, 990, 0.07, 0.018, "triangle");
  } else if (kind === "error") {
    blip(ac, now, 220, 0.09, 0.03, "sawtooth");
    blip(ac, now + 0.1, 160, 0.12, 0.022, "sawtooth");
  } else if (kind === "toggle") {
    blip(ac, now, 520, 0.04, 0.018, "square");
    blip(ac, now + 0.05, 780, 0.05, 0.016, "square");
  }
}
