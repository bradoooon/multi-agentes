from __future__ import annotations

import time
from contextlib import contextmanager

from rich.console import Console

console = Console()


def event(agent: str, started: float, status: str, detail: str, **extra) -> dict:
    return {
        "agent": agent,
        "status": status,
        "detail": detail,
        "seconds": round(time.perf_counter() - started, 2),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        **extra,
    }


@contextmanager
def banner(agent: str, icon: str = "🤖"):
    console.rule(f"{icon} {agent}")
    yield
