// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

/** Shared data cache. Views read through here so tab switches cost no network. */

interface Entry {
  at: number;
  value: unknown;
}

export class Cache {
  private store = new Map<string, Entry>();
  private inflight = new Map<string, Promise<unknown>>();

  constructor(private ttlMs = 60_000) {}

  get<T>(key: string): T | null {
    const hit = this.store.get(key);
    if (!hit) return null;
    if (Date.now() - hit.at > this.ttlMs) {
      this.store.delete(key);
      return null;
    }
    return hit.value as T;
  }

  set<T>(key: string, value: T): T {
    this.store.set(key, { at: Date.now(), value });
    return value;
  }

  /** Load once; concurrent callers share the same promise. */
  async load<T>(key: string, loader: () => Promise<T>, force = false): Promise<T> {
    if (!force) {
      const hit = this.get<T>(key);
      if (hit !== null) return hit;
      const pending = this.inflight.get(key);
      if (pending) return (await pending) as T;
    }
    const promise = loader()
      .then((v) => this.set(key, v))
      .finally(() => this.inflight.delete(key));
    this.inflight.set(key, promise);
    return (await promise) as T;
  }

  /** Drop by prefix. No prefix clears everything. */
  drop(prefix = ""): void {
    if (!prefix) {
      this.store.clear();
      this.inflight.clear();
      return;
    }
    for (const k of [...this.store.keys()]) if (k.startsWith(prefix)) this.store.delete(k);
    for (const k of [...this.inflight.keys()]) if (k.startsWith(prefix)) this.inflight.delete(k);
  }
}

/** WebSocket with exponential backoff. */
export class Live {
  private ws: WebSocket | null = null;
  private tries = 0;
  private stopped = false;

  constructor(
    private path: string,
    private onChange: (groupId: string) => void,
    private onState: (up: boolean) => void,
  ) {}

  start(): void {
    if (this.stopped) return;
    const proto = location.protocol === "https:" ? "wss" : "ws";
    let ws: WebSocket;
    try {
      ws = new WebSocket(`${proto}://${location.host}${this.path}`);
    } catch {
      this.retry();
      return;
    }
    this.ws = ws;

    ws.onopen = () => {
      this.tries = 0;
      this.onState(true);
    };
    ws.onmessage = (ev) => {
      try {
        const data = JSON.parse(String(ev.data)) as { type?: string; group_id?: string };
        if (data.type === "ping") return;
        this.onChange(data.group_id ?? "");
      } catch {
        /* ignore malformed frame */
      }
    };
    ws.onclose = () => {
      this.onState(false);
      this.retry();
    };
    ws.onerror = () => ws.close();
  }

  private retry(): void {
    if (this.stopped) return;
    const delay = Math.min(30_000, 700 * 2 ** this.tries++);
    window.setTimeout(() => this.start(), delay);
  }

  stop(): void {
    this.stopped = true;
    this.ws?.close();
  }
}
