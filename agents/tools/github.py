"""Integración opcional con GitHub (issues para GitHub Projects y comentarios en PR)."""
from __future__ import annotations

import json
import urllib.request

from agents.config import settings

API = "https://api.github.com"


def _request(method: str, url: str, payload: dict | None = None) -> dict:
    req = urllib.request.Request(
        url,
        method=method,
        data=json.dumps(payload).encode() if payload else None,
        headers={
            "Authorization": f"Bearer {settings.github_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:  # nosec B310 - URL fija de la API
        return json.loads(resp.read() or b"{}")


def enabled() -> bool:
    return bool(settings.github_token and settings.github_repository)


def create_issue(title: str, body: str, labels: list[str]) -> str | None:
    if not enabled():
        return None
    data = _request("POST", f"{API}/repos/{settings.github_repository}/issues",
                    {"title": title, "body": body, "labels": labels})
    return data.get("html_url")


def comment_pr(pr_number: int, body: str) -> str | None:
    if not enabled():
        return None
    data = _request("POST", f"{API}/repos/{settings.github_repository}/issues/{pr_number}/comments",
                    {"body": body})
    return data.get("html_url")
