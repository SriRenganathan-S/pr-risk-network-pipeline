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

OUTPUT_DIR = "../data/raw/issues"


def fetch_issues(repo):
    """
    Fetch all issues for a repo.
    Note: GitHub's /issues endpoint actually returns BOTH issues and pull requests,
    since a PR is technically a special type of issue in GitHub's data model.
    We filter out PRs here so we're left with "true" issues only.
    """
    url = f"{BASE_URL}/repos/{repo}/issues"
    params = {"state": "all", "sort": "created", "direction": "desc"}
    print(f"Fetching issues for {repo}...")
    raw_items = get_paginated(url, params)

    true_issues = [item for item in raw_items if "pull_request" not in item]
    print(
        f"  Total items fetched: {len(raw_items)} (of which {len(true_issues)} are true issues, "
        f"{len(raw_items) - len(true_issues)} were PRs and filtered out)"
    )
    return true_issues


def save_to_file(repo, data):
    """Write fetched issue records to the dated repository JSON file."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    safe_repo_name = repo.replace("/", "_")
    timestamp = datetime.now().strftime("%Y%m%d")
    filepath = os.path.join(OUTPUT_DIR, f"{safe_repo_name}_{timestamp}.json")

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    print(f"  Saved to {filepath}")


def main():
    """Fetch and save issues for each configured repository."""
    for repo in REPOS:
        issues = fetch_issues(repo)
        save_to_file(repo, issues)


if __name__ == "__main__":
    main()
