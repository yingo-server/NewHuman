from __future__ import annotations

from newhuman.runtime.router import Router


class RuntimeRegistry:
    def __init__(self, runtime_factory):
        self.runtime_factory = runtime_factory
        self.runtimes = {}
        self.router = Router()

    def get(self, group_id: str):
        if group_id not in self.runtimes:
            self.runtimes[group_id] = self.runtime_factory(group_id)
        return self.runtimes[group_id]
