from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Iterator

import requests


@dataclass
class PRFile:
    filename: str
    additions: int


@dataclass
class PullRequest:
    number: int
    author_login: str
    author_name: str
    avatar_url: str
    merged_at: datetime
    merge_commit_sha: str = ""
    files: list[PRFile] = field(default_factory=list)


class GitHubClient:
    BASE = "https://api.github.com"
    REPO = "PostHog/posthog"

    def __init__(self, token: str) -> None:
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        })

    def _get(self, path: str, params: dict | None = None) -> dict | list:
        url = f"{self.BASE}{path}"
        while True:
            resp = self.session.get(url, params=params)
            if resp.status_code == 403 and "rate limit" in resp.text.lower():
                reset = int(resp.headers.get("X-RateLimit-Reset", time.time() + 60))
                wait = max(reset - time.time(), 1)
                print(f"  Rate limited — sleeping {wait:.0f}s")
                time.sleep(wait)
                continue
            resp.raise_for_status()
            return resp.json()

    def _paginate(self, path: str, params: dict | None = None) -> Iterator[list]:
        params = dict(params or {})
        params.setdefault("per_page", 100)
        page = 1
        while True:
            params["page"] = page
            data = self._get(path, params)
            if not data:
                break
            yield data
            if len(data) < params["per_page"]:
                break
            page += 1

    def get_merged_prs(self, start: date, end: date) -> list[PullRequest]:
        start_dt = datetime(start.year, start.month, start.day, tzinfo=timezone.utc)
        end_dt = datetime(end.year, end.month, end.day, 23, 59, 59, tzinfo=timezone.utc)

        prs: list[PullRequest] = []
        params = {"state": "closed", "sort": "updated", "direction": "desc", "base": "master"}

        for page in self._paginate(f"/repos/{self.REPO}/pulls", params):
            stop = False
            for pr in page:
                if not pr.get("merged_at"):
                    continue
                merged_at = datetime.fromisoformat(pr["merged_at"].replace("Z", "+00:00"))
                if merged_at > end_dt:
                    continue
                if merged_at < start_dt:
                    stop = True
                    continue
                user = pr.get("user") or {}
                prs.append(PullRequest(
                    number=pr["number"],
                    author_login=user.get("login", "unknown"),
                    author_name=user.get("name") or user.get("login", "unknown"),
                    avatar_url=user.get("avatar_url", ""),
                    merged_at=merged_at,
                    merge_commit_sha=pr.get("merge_commit_sha") or "",
                ))
            if stop:
                break

        return prs

    def get_pr_files(self, pr_number: int) -> list[PRFile]:
        files: list[PRFile] = []
        for page in self._paginate(f"/repos/{self.REPO}/pulls/{pr_number}/files"):
            for f in page:
                files.append(PRFile(
                    filename=f["filename"],
                    additions=f.get("additions", 0),
                ))
        return files

    def enrich_prs(self, prs: list[PullRequest]) -> None:
        from tqdm import tqdm
        for pr in tqdm(prs, desc="Fetching PR files"):
            pr.files = self.get_pr_files(pr.number)
