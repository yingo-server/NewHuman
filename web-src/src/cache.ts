// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

interface Entry<T> {
  at: number;
  value: T;
}

/**
 * Data cache shared by every view.
 *
 * Views read through here instead of calling fetch directly, so switching tabs
 * does not refetch. An SSE change notice invalidates only the affected keys.
 */
export class DataCache {
  private readonly store = new Map<string, Entry<unknown>>();
  private readonly inflight = new Map<string, Promise<unknown>>();

  constructor(private readonly ttlMs = 60_000) {}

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

  /** Fetch once even when several callers ask at the same time. */
  async resolve<T>(key: string, load: () => Promise<T>, force = false): Promise<T> {
    if (!force) {
      const cached = this.get<T>(key);
      if (cached !== null) return cached;
      const pending = this.inflight.get(key);
      if (pending) return (await pending) as T;
    }
    const promise = load()
      .then((value) => this.set(key, value))
      .finally(() => this.inflight.delete(key));
    this.inflight.set(key, promise);
    return (await promise) as T;
  }

  /** Drop keys matching a prefix. An empty prefix clears everything. */
  drop(prefix = ""): void {
    if (!prefix) {
      this.store.clear();
      this.inflight.clear();
      return;
    }
    for (const key of [...this.store.keys()]) {
      if (key.startsWith(prefix)) this.store.delete(key);
    }
    for (const key of [...this.inflight.keys()]) {
      if (key.startsWith(prefix)) this.inflight.delete(key);
    }
  }

  size(): number {
    return this.store.size;
  }
}

/** WebSocket client with automatic reconnect. */
export class LiveSocket {
  private ws: WebSocket | null = null;
  private retry = 0;
  private closed = false;

  constructor(
    private readonly url: string,
    private readonly onChange: (groupId: string) => void,
    private readonly onState: (ok: boolean) => void,
  ) {}

  connect(): void {
    if (this.closed) return;
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}${this.url}`);
    this.ws = ws;

    ws.onopen = () => {
      this.retry = 0;
      this.onState(true);
    };
    ws.onmessage = (ev) => {
      try {
        const data = JSON.parse(String(ev.data)) as { group_id?: string; type?: string };
        if (data.type === "ping") return;
        this.onChange(data.group_id ?? "");
      } catch {
        /* ignore malformed frame */
      }
    };
    ws.onclose = () => {
      this.onState(false);
      if (this.closed) return;
      const delay = Math.min(30_000, 800 * 2 ** this.retry++);
      window.setTimeout(() => this.connect(), delay);
    };
    ws.onerror = () => ws.close();
  }

  close(): void {
    this.closed = true;
    this.ws?.close();
  }
}
