#!/usr/bin/env python3
import glob
import json
import os
import time
from datetime import datetime

from github_client import BASE_URL, HEADERS, session

REPOS = [
    "psf/requests",
    "pallets/flask",
    "tiangolo/fastapi",
]

PR_INPUT_DIR = "../data/raw/pull_requests"
OUTPUT_DIR = "../data/raw/pr_details"


def load_latest_pr_file(repo):
    """Load the newest raw pull-request JSON list for repo."""
    safe_repo_name = repo.replace("/", "_")
    pattern = os.path.join(PR_INPUT_DIR, f"{safe_repo_name}_*.json")
    files = sorted(glob.glob(pattern))
    if not files:
        raise FileNotFoundError(f"No pull request file found for {repo}.")
    with open(files[-1], "r", encoding="utf-8") as f:
        return json.load(f)


def get_output_path(repo):
    """Create and return the dated output path for repo details."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    safe_repo_name = repo.replace("/", "_")
    timestamp = datetime.now().strftime("%Y%m%d")
    return os.path.join(OUTPUT_DIR, f"{safe_repo_name}_{timestamp}.json")


def save_to_file(filepath, data):
    """Serialize PR detail records as indented JSON at filepath."""
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def fetch_pr_details_for_repo(repo):
    """Fetch and checkpoint detailed API fields for every PR in repo."""
    pull_requests = load_latest_pr_file(repo)
    print(f"Fetching PR details for {len(pull_requests)} PRs in {repo}...")

    filepath = get_output_path(repo)
    details = []

    for i, pr in enumerate(pull_requests):
        pr_number = pr["number"]
        url = f"{BASE_URL}/repos/{repo}/pulls/{pr_number}"

        try:
            response = session.get(url, headers=HEADERS, timeout=30)
        except Exception as e:  # noqa: BLE001
            print(f"  Network error on PR #{pr_number}: {e}")
            continue

        if response.status_code == 200:
            data = response.json()
            details.append(
                {
                    "repo": repo,
                    "pr_number": pr_number,
                    "additions": data.get("additions"),
                    "deletions": data.get("deletions"),
                    "changed_files": data.get("changed_files"),
                    "comments": data.get("comments"),
                    "review_comments": data.get("review_comments"),
                    "commits": data.get("commits"),
                }
            )
        elif response.status_code == 403 and "rate limit" in response.text.lower():
            print(f"  Secondary rate limit hit on PR #{pr_number}. Waiting 60s...")
            time.sleep(60)
        else:
            print(f"  Skipping PR #{pr_number}: status {response.status_code}")

        time.sleep(0.3)

        if (i + 1) % 200 == 0:
            save_to_file(filepath, details)
            print(
                f"  Checkpoint: {i + 1}/{len(pull_requests)} PRs processed, "
                f"{len(details)} saved so far..."
            )

    save_to_file(filepath, details)
    print(f"  Total PR details fetched for {repo}: {len(details)}")


def main():
    """Fetch PR details for every configured repository."""
    for repo in REPOS:
        fetch_pr_details_for_repo(repo)


if __name__ == "__main__":
    main()
