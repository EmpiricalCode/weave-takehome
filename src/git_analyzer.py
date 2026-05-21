from __future__ import annotations

import os
import subprocess
from collections import defaultdict

from tqdm import tqdm


def _run(cmd: list[str], cwd: str) -> str:
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return result.stdout


def get_surviving_lines(
    repo_path: str,
    files: list[str],
    commit_shas: set[str],
) -> dict[str, dict[str, int]]:
    """
    Returns {commit_sha: {filename: surviving_loc_count}}.
    Only counts lines in current HEAD whose commit is in commit_shas.
    """
    surviving: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for filename in tqdm(files, desc="Running git blame"):
        filepath = os.path.join(repo_path, filename)
        if not os.path.exists(filepath):
            continue

        blame_output = _run(
            ["git", "blame", "--porcelain", filename],
            cwd=repo_path,
        )
        if not blame_output:
            continue

        _parse_blame(blame_output, filename, commit_shas, surviving)

    return {sha: dict(files) for sha, files in surviving.items()}


def _parse_blame(
    output: str,
    filename: str,
    commit_shas: set[str],
    surviving: dict[str, dict[str, int]],
) -> None:
    """
    Porcelain blame format: each hunk starts with a line:
      <40-char sha> <orig_line> <final_line> <num_lines>
    followed by header key-value pairs, then a line starting with TAB (the actual code line).
    We count num_lines for the hunk if the sha is in our window set.
    """
    lines = output.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        # Hunk header: 40-char hex sha followed by 3 integers
        if len(line) >= 40 and all(c in "0123456789abcdef" for c in line[:40]):
            parts = line.split()
            if len(parts) >= 4:
                sha = parts[0]
                try:
                    num_lines = int(parts[3])
                except (ValueError, IndexError):
                    num_lines = 1
                if sha in commit_shas:
                    surviving[sha][filename] += num_lines
        i += 1
