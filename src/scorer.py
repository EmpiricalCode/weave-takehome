from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from classifier import CATEGORY_WEIGHTS, Category
from github_client import PullRequest


@dataclass
class CategoryBreakdown:
    surviving_loc: int = 0
    total_loc_added: int = 0
    survival_rate: float = 0.0
    score: float = 0.0


@dataclass
class ContributorScore:
    login: str
    name: str
    avatar_url: str
    total_score: float
    pr_count: int
    breakdown: dict[str, CategoryBreakdown] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "login": self.login,
            "name": self.name,
            "avatar_url": self.avatar_url,
            "total_score": round(self.total_score, 4),
            "pr_count": self.pr_count,
            "breakdown": {
                cat: {
                    "surviving_loc": b.surviving_loc,
                    "total_loc_added": b.total_loc_added,
                    "survival_rate": round(b.survival_rate, 4),
                    "score": round(b.score, 4),
                }
                for cat, b in self.breakdown.items()
                if b.total_loc_added > 0
            },
        }


def compute_scores(
    prs: list[PullRequest],
    surviving: dict[str, dict[str, int]],
    classifications: dict[str, str],
) -> list[ContributorScore]:
    # Build merge_commit_sha → login mapping (one squash commit per PR)
    commit_to_login: dict[str, str] = {}
    for pr in prs:
        if pr.merge_commit_sha:
            commit_to_login[pr.merge_commit_sha] = pr.author_login

    # Build (login, filename) → total_additions from GitHub API
    total_additions: dict[tuple[str, str], int] = defaultdict(int)
    for pr in prs:
        for f in pr.files:
            if f.additions > 0:
                total_additions[(pr.author_login, f.filename)] += f.additions

    # Aggregate surviving_loc per (login, filename) from git blame results
    surviving_by_contributor: dict[tuple[str, str], int] = defaultdict(int)
    for sha, file_counts in surviving.items():
        login = commit_to_login.get(sha)
        if not login:
            continue
        for filename, count in file_counts.items():
            surviving_by_contributor[(login, filename)] += count

    # Collect contributor metadata
    contributor_meta: dict[str, dict] = {}
    pr_counts: dict[str, int] = defaultdict(int)
    for pr in prs:
        contributor_meta[pr.author_login] = {
            "name": pr.author_name,
            "avatar_url": pr.avatar_url,
        }
        pr_counts[pr.author_login] += 1

    # Score per contributor
    all_logins = set(login for (login, _) in total_additions.keys())
    scores: list[ContributorScore] = []

    for login in all_logins:
        breakdown: dict[str, CategoryBreakdown] = {cat: CategoryBreakdown() for cat in CATEGORY_WEIGHTS}

        files_for_login = {fname for (l, fname) in total_additions if l == login}
        for filename in files_for_login:
            total = total_additions[(login, filename)]
            if total == 0:
                continue

            survived = surviving_by_contributor.get((login, filename), 0)
            survived = min(survived, total)
            survival_rate = survived / total

            category: Category = classifications.get(filename, "config")
            importance = CATEGORY_WEIGHTS.get(category, 1)

            file_score = survival_rate * survived * importance

            b = breakdown[category]
            b.surviving_loc += survived
            b.total_loc_added += total
            b.score += file_score

        # Compute per-category survival rates
        for b in breakdown.values():
            if b.total_loc_added > 0:
                b.survival_rate = b.surviving_loc / b.total_loc_added

        total_score = sum(b.score for b in breakdown.values())
        meta = contributor_meta.get(login, {})

        scores.append(ContributorScore(
            login=login,
            name=meta.get("name") or login,
            avatar_url=meta.get("avatar_url", ""),
            total_score=total_score,
            pr_count=pr_counts[login],
            breakdown=breakdown,
        ))

    scores.sort(key=lambda s: s.total_score, reverse=True)
    return scores
