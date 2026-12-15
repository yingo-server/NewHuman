#!/usr/bin/env python3
"""Self-test adapter: echoes the vector's `expect` so the runner itself can be tested."""
import json
import sys

case = json.load(sys.stdin)
print(json.dumps(case.get("expect", {}), ensure_ascii=False))
