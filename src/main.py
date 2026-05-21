from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

from dotenv import load_dotenv

load_dotenv()

# Allow imports from src/
sys.path.insert(0, os.path.dirname(__file__))

from classifier import FileClassifier
from git_analyzer import get_surviving_lines
from github_client import GitHubClient
from scorer import compute_scores

OUTPUT_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "output.json")
WINDOW_DAYS = 90


def main() -> None:
    github_token = os.environ.get("GITHUB_TOKEN")
    openai_key = os.environ.get("OPENAI_API_KEY")
    repo_path = os.environ.get("POSTHOG_REPO_PATH", "./posthog")

    if not github_token:
        print("ERROR: GITHUB_TOKEN env var is required")
        sys.exit(1)
    if not openai_key:
        print("ERROR: OPENAI_API_KEY env var is required")
        sys.exit(1)

    repo_path = os.path.abspath(repo_path)
    if not os.path.isdir(repo_path):
        print(f"ERROR: repo not found at {repo_path}")
        sys.exit(1)

    end = date.today()
    start = end - timedelta(days=WINDOW_DAYS)
    print(f"Window: {start} → {end}")

    # Step 1: Fetch PRs
    print("\n[1/4] Fetching merged PRs from GitHub...")
    client = GitHubClient(github_token)
    prs = client.get_merged_prs(start, end)
    print(f"  Found {len(prs)} merged PRs")

    print("\n[2/4] Fetching PR files and commits...")
    client.enrich_prs(prs)

    # Step 2: Collect all unique files and commit SHAs
    all_files: set[str] = set()
    all_commit_shas: set[str] = set()
    for pr in prs:
        for f in pr.files:
            if f.additions > 0:
                all_files.add(f.filename)
        if pr.merge_commit_sha:
            all_commit_shas.add(pr.merge_commit_sha)

    print(f"\n  Unique files touched: {len(all_files)}")
    print(f"  Unique commits: {len(all_commit_shas)}")

    # Step 3: Classify files
    print("\n[3/4] Classifying files...")
    classifier = FileClassifier(openai_key)
    classifications = classifier.classify(list(all_files))

    # Step 4: Git blame for surviving lines
    print("\n[4/4] Running git blame to measure code survival...")
    surviving = get_surviving_lines(repo_path, list(all_files), all_commit_shas)

    # Step 5: Score
    print("\nScoring contributors...")
    scores = compute_scores(prs, surviving, classifications)

    # Step 6: Write output
    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "contributors": [s.to_dict() for s in scores],
    }

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w") as f:
        json.dump(output, f, indent=2)

    print(f"\nDone. {len(scores)} contributors scored.")
    print(f"Output written to: {OUTPUT_PATH}")
    print("\nTop 10 contributors:")
    for i, s in enumerate(scores[:10], 1):
        print(f"  {i:2}. {s.login:<30} score={s.total_score:>10.1f}  PRs={s.pr_count}")


if __name__ == "__main__":
    main()
