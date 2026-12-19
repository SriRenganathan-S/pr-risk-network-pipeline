#!/usr/bin/env python3
import glob
import json
import os
import time
from datetime import datetime

from github_client import BASE_URL, get_paginated

REPOS = [
    "psf/requests",
    "pallets/flask",
    "tiangolo/fastapi",
]

PR_INPUT_DIR = "../data/raw/pull_requests"
OUTPUT_DIR = "../data/raw/reviews"


def load_latest_pr_file(repo):
    """Load the newest raw pull-request JSON list for repo."""
    safe_repo_name = repo.replace("/", "_")
    pattern = os.path.join(PR_INPUT_DIR, f"{safe_repo_name}_*.json")
    files = sorted(glob.glob(pattern))
    if not files:
        raise FileNotFoundError(
            f"No pull request file found for {repo}. Run ingest_pull_requests.py first."
        )
    latest_file = files[-1]
    with open(latest_file, "r", encoding="utf-8") as f:
        return json.load(f)


def get_output_path(repo):
    """Create and return the dated review output path for repo."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    safe_repo_name = repo.replace("/", "_")
    timestamp = datetime.now().strftime("%Y%m%d")
    return os.path.join(OUTPUT_DIR, f"{safe_repo_name}_{timestamp}.json")


def save_to_file(filepath, data):
    """Serialize review records as indented JSON at filepath."""
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def fetch_reviews_for_repo(repo):
    """Fetch, annotate, and checkpoint reviews for every PR in repo."""
    pull_requests = load_latest_pr_file(repo)
    print(f"Fetching reviews for {len(pull_requests)} PRs in {repo}...")

    filepath = get_output_path(repo)
    all_reviews = []

    for i, pr in enumerate(pull_requests):
        pr_number = pr["number"]
        url = f"{BASE_URL}/repos/{repo}/pulls/{pr_number}/reviews"
        reviews = get_paginated(url)

        for review in reviews:
            review["pr_number"] = pr_number

        all_reviews.extend(reviews)

        # Small pause between requests to avoid triggering GitHub's secondary rate limit
        time.sleep(0.5)

        # Checkpoint: save progress to disk every 100 PRs, so a crash
        # never loses more than ~100 PRs' worth of work
        if (i + 1) % 100 == 0:
            save_to_file(filepath, all_reviews)
            print(
                f"  Checkpoint saved: {i + 1}/{len(pull_requests)} PRs, "
                f"{len(all_reviews)} reviews so far..."
            )

    save_to_file(filepath, all_reviews)
    print(f"  Total reviews fetched for {repo}: {len(all_reviews)}")
    print(f"  Final save to {filepath}")


def main():
    """Fetch and save reviews for each configured repository."""
    for repo in REPOS:
        fetch_reviews_for_repo(repo)


if __name__ == "__main__":
    main()
