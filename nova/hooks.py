from __future__ import annotations

import time

from strands.hooks import AfterToolCallEvent, BeforeToolCallEvent, HookProvider, HookRegistry


class ObservabilityPlugin(HookProvider):
    """Records per-tool timing and builds a call log for the session metrics display."""

    def __init__(self) -> None:
        self._timers: dict[str, float] = {}
        self.tool_calls: list[dict] = []

    def register_hooks(self, registry: HookRegistry, **kwargs: object) -> None:
        registry.add_callback(BeforeToolCallEvent, self._before_tool)
        registry.add_callback(AfterToolCallEvent, self._after_tool)

    def _before_tool(self, event: BeforeToolCallEvent) -> None:
        name = event.tool_use.get("name", "unknown") if isinstance(event.tool_use, dict) else "unknown"
        self._timers[name] = time.monotonic()

    def _after_tool(self, event: AfterToolCallEvent) -> None:
        name = event.tool_use.get("name", "unknown") if isinstance(event.tool_use, dict) else "unknown"
        elapsed = time.monotonic() - self._timers.pop(name, time.monotonic())
        self.tool_calls.append({"tool": name, "elapsed_s": round(elapsed, 2)})

    def summary(self) -> str:
        if not self.tool_calls:
            return ""
        lines = ["Tool call log:"]
        for call in self.tool_calls:
            lines.append(f"  {call['tool']:<42} {call['elapsed_s']:.2f}s")
        return "\n".join(lines)
