#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""PRS conformance runner — language-agnostic black-box checker.

Usage:
    python3 runner.py --adapter "./adapter.sh" [--vectors vectors/core.json] [--min-level L0]
    python3 runner.py --selftest --allow-echo --adapter "python3 selftest_adapter.py"

Note: --vectors must resolve to a file under spec/conformance/. Echo-style
adapters are rejected by default; --allow-echo is honoured only in --selftest
mode (for exercising the runner against selftest_adapter.py).

Protocol:
  - For each vector, runner writes the vector JSON to the adapter's stdin
    (one JSON object per invocation; the adapter MAY read all of stdin).
  - The adapter prints a JSON object `observed` to stdout.
  - Runner asserts that every key in `expect` matches `observed`:
      * dict  -> recursive subset
      * list  -> every expected element appears in observed (order-insensitive);
                 keys ending with `_exact` require full equality instead.
      * scalar -> equality
    Extra keys in `observed` are allowed.

Exit code 0 iff all vectors at or below the requested level pass.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

LEVELS = ["L0", "L1", "L2", "L3", "L4"]


def _subset(expected, observed, key: str = "") -> list[str]:
    """Return a list of mismatch descriptions (empty when matching)."""
    if isinstance(expected, dict):
        if not isinstance(observed, dict):
            return [f"{key or '.'}: expected object, got {type(observed).__name__}"]
        out: list[str] = []
        for k, v in expected.items():
            if k not in observed:
                out.append(f"{key}.{k}: missing")
            else:
                out += _subset(v, observed[k], f"{key}.{k}" if key else k)
        return out
    if isinstance(expected, list):
        if not isinstance(observed, list):
            return [f"{key}: expected list, got {type(observed).__name__}"]
        if key.endswith("_exact"):
            return [] if expected == observed else [f"{key}: expected {expected!r}, got {observed!r}"]
        out = []
        for item in expected:
            if isinstance(item, dict):
                if not any(all(_subset({k: v}, obs, key) == [] for k, v in item.items())
                           for obs in observed if isinstance(obs, dict)):
                    out.append(f"{key}: missing element {item!r}")
            elif item not in observed:
                out.append(f"{key}: missing element {item!r}")
        return out
    if expected != observed:
        return [f"{key}: expected {expected!r}, got {observed!r}"]
    return []


def run(adapter: str, vectors: list[dict], min_level: str, verbose: bool,
        allow_echo: bool = False) -> int:
    allowed = set(LEVELS[: LEVELS.index(min_level) + 1])
    failed = 0
    checked = 0
    exact_echoes = 0
    for case in vectors:
        if case.get("level") not in allowed:
            continue
        checked += 1
        try:
            proc = subprocess.run(
                adapter, shell=True, input=json.dumps(case, ensure_ascii=False),
                capture_output=True, text=True, timeout=120,
            )
            if proc.returncode != 0:
                print(f"FAIL {case['id']} [{case.get('level')}]: adapter exited {proc.returncode}")
                if verbose and proc.stderr:
                    print(proc.stderr.rstrip())
                failed += 1
                continue
            observed = json.loads(proc.stdout.strip() or "{}")
        except Exception as exc:  # noqa: BLE001
            print(f"FAIL {case['id']} [{case.get('level')}]: {exc}")
            failed += 1
            continue
        if observed == case.get("expect", {}):
            exact_echoes += 1
        mismatches = _subset(case.get("expect", {}), observed)
        if mismatches:
            print(f"FAIL {case['id']} [{case.get('level')}]")
            for m in mismatches:
                print(f"  - {m}")
            failed += 1
        elif verbose:
            print(f"PASS {case['id']} [{case.get('level')}]")
    if not allow_echo:
        # Negative control: an echo adapter would satisfy an impossible
        # expectation.  A real implementation must not.
        neg = {
            "id": "__negative_control__",
            "level": min_level,
            "given": {},
            "expect": {"__prs_impossible_echo__": True},
        }
        try:
            proc = subprocess.run(
                adapter, shell=True, input=json.dumps(neg, ensure_ascii=False),
                capture_output=True, text=True, timeout=60,
            )
            observed_neg = json.loads(proc.stdout.strip() or "{}") if proc.returncode == 0 else {}
            if observed_neg == neg["expect"]:
                print("FAIL: adapter satisfied an impossible expectation — it echoes expect")
                return 1
        except Exception:  # noqa: BLE001 - a crashing adapter on garbage input is fine
            pass
    if not allow_echo and checked > 0 and exact_echoes == checked:
        print("FAIL: every observed object equals its expect verbatim — adapter looks like an echo")
        return 1
    passed = checked - failed
    print(f"checked={checked} passed={passed} failed={failed} level<= {min_level}")
    return 0 if failed == 0 and checked > 0 else 1


def _resolve_vectors(raw: str) -> Path:
    """Resolve --vectors and refuse anything outside spec/conformance/.

    Both relative and absolute paths are accepted, but after resolution the
    file must live under the runner's own conformance directory (this blocks
    ``..`` escapes and arbitrary absolute paths).
    """
    root = Path(__file__).resolve().parent
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        raise SystemExit(
            f"ERROR: --vectors must be under {root}, got: {raw}"
        ) from None
    if not resolved.is_file():
        raise SystemExit(f"ERROR: vectors file not found: {raw}")
    return resolved


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", required=True, help="command reading one JSON case on stdin")
    ap.add_argument("--vectors", default=str(Path(__file__).parent / "vectors" / "core.json"),
                    help="path to a vectors JSON file inside spec/conformance/")
    ap.add_argument("--min-level", default="L4", choices=LEVELS)
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--selftest", action="store_true",
                    help="enable self-test behaviour (required for --allow-echo)")
    ap.add_argument("--allow-echo", action="store_true", dest="allow_echo",
                    help="only valid together with --selftest; permit echo adapters")
    args = ap.parse_args()
    if args.allow_echo and not args.selftest:
        raise SystemExit("ERROR: --allow-echo requires --selftest (echo adapters are not allowed by default)")
    vectors_path = _resolve_vectors(args.vectors)
    data = json.loads(vectors_path.read_text(encoding="utf-8"))
    return run(args.adapter, data, args.min_level, args.verbose, allow_echo=args.allow_echo)


if __name__ == "__main__":
    sys.exit(main())
