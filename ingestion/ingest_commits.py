#!/usr/bin/env python3
import json
import os
from datetime import datetime

from github_client import BASE_URL, get_paginated

REPOS = [
    "psf/requests",
    "pallets/flask",
    "tiangolo/fastapi",
]

OUTPUT_DIR = "../data/raw/commits"


def fetch_commits(repo):
    """Fetch commit history for a given repo."""
    url = f"{BASE_URL}/repos/{repo}/commits"
    params = {}
    print(f"Fetching commits for {repo}...")
    commits = get_paginated(url, params)
    print(f"  Total commits fetched for {repo}: {len(commits)}")
    return commits


def save_to_file(repo, data):
    """Write fetched commit records to the dated repository JSON file."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    safe_repo_name = repo.replace("/", "_")
    timestamp = datetime.now().strftime("%Y%m%d")
    filepath = os.path.join(OUTPUT_DIR, f"{safe_repo_name}_{timestamp}.json")

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    print(f"  Saved to {filepath}")


def main():
    """Fetch and save commits for each configured repository."""
    for repo in REPOS:
        commits = fetch_commits(repo)
        save_to_file(repo, commits)


if __name__ == "__main__":
    main()
