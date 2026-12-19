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

OUTPUT_DIR = "../data/raw/pull_requests"


def fetch_pull_requests(repo):
    """Fetch all pull requests (open + closed + merged) for a given repo."""
    url = f"{BASE_URL}/repos/{repo}/pulls"
    params = {"state": "all", "sort": "created", "direction": "desc"}
    print(f"Fetching pull requests for {repo}...")
    pull_requests = get_paginated(url, params)
    print(f"  Total pull requests fetched for {repo}: {len(pull_requests)}")
    return pull_requests


def save_to_file(repo, data):
    """Save raw JSON data to a file, organized by repo and date."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    safe_repo_name = repo.replace("/", "_")
    timestamp = datetime.now().strftime("%Y%m%d")
    filepath = os.path.join(OUTPUT_DIR, f"{safe_repo_name}_{timestamp}.json")

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    print(f"  Saved to {filepath}")


def main():
    """Fetch and save pull requests for each configured repository."""
    for repo in REPOS:
        pull_requests = fetch_pull_requests(repo)
        save_to_file(repo, pull_requests)


if __name__ == "__main__":
    main()
