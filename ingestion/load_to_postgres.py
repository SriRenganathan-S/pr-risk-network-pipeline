#!/usr/bin/env python3
import glob
import json
import os

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()

# Connection to Postgres running in Docker.
# Note: we use port 5433 here (not 5432) because this script runs on your
# Windows machine directly, OUTSIDE Docker's internal network - so we connect
# through the host-mapped port, same as pgAdmin would if it ran outside Docker too.
DB_USER = os.getenv("WAREHOUSE_USER", "devuser")
DB_PASSWORD = os.getenv("WAREHOUSE_PASSWORD", "devpassword")
DB_NAME = os.getenv("WAREHOUSE_DB", "pr_risk_pipeline")
DB_HOST = "localhost"
DB_PORT = "5433"

engine = create_engine(
    f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)

RAW_DATA_DIR = "../data/raw"
REPOS = [
    "psf/requests",
    "pallets/flask",
    "tiangolo/fastapi",
]


def load_latest_json(folder, repo):
    """Load the most recently saved JSON file for a repo from a given data folder."""
    safe_repo_name = repo.replace("/", "_")
    pattern = os.path.join(RAW_DATA_DIR, folder, f"{safe_repo_name}_*.json")
    files = sorted(glob.glob(pattern))
    if not files:
        print(f"  WARNING: No file found for {repo} in {folder}, skipping.")
        return None
    latest_file = files[-1]
    with open(latest_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    print(f"  Loaded {len(data)} records from {latest_file}")
    return data


def flatten_pull_requests(repo, data):
    """Extract the fields we actually care about from GitHub's deeply nested PR objects."""
    rows = []
    for pr in data:
        rows.append(
            {
                "repo": repo,
                "pr_number": pr.get("number"),
                "title": pr.get("title"),
                "state": pr.get("state"),
                "user_login": pr.get("user", {}).get("login") if pr.get("user") else None,
                "created_at": pr.get("created_at"),
                "updated_at": pr.get("updated_at"),
                "closed_at": pr.get("closed_at"),
                "merged_at": pr.get("merged_at"),
                "draft": pr.get("draft"),
                "comments_url": pr.get("comments_url"),
                "html_url": pr.get("html_url"),
            }
        )
    return pd.DataFrame(rows)


def flatten_commits(repo, data):
    """Convert nested GitHub commit objects into a tabular DataFrame."""
    rows = []
    for commit in data:
        commit_info = commit.get("commit", {})
        author_info = commit_info.get("author", {}) or {}
        github_author = commit.get("author") or {}
        rows.append(
            {
                "repo": repo,
                "sha": commit.get("sha"),
                "author_name": author_info.get("name"),
                "author_email": author_info.get("email"),
                "author_login": github_author.get("login"),
                "commit_date": author_info.get("date"),
                "message": commit_info.get("message"),
                "html_url": commit.get("html_url"),
            }
        )
    return pd.DataFrame(rows)


def flatten_reviews(repo, data):
    """Convert nested review objects into a tabular DataFrame."""
    rows = []
    for review in data:
        rows.append(
            {
                "repo": repo,
                "pr_number": review.get("pr_number"),
                "review_id": review.get("id"),
                "reviewer_login": (
                    review.get("user", {}).get("login") if review.get("user") else None
                ),
                "state": review.get("state"),
                "submitted_at": review.get("submitted_at"),
                "html_url": review.get("html_url"),
            }
        )
    return pd.DataFrame(rows)


def flatten_issues(repo, data):
    """Convert nested issue objects into a tabular DataFrame."""
    rows = []
    for issue in data:
        rows.append(
            {
                "repo": repo,
                "issue_number": issue.get("number"),
                "title": issue.get("title"),
                "state": issue.get("state"),
                "user_login": issue.get("user", {}).get("login") if issue.get("user") else None,
                "created_at": issue.get("created_at"),
                "updated_at": issue.get("updated_at"),
                "closed_at": issue.get("closed_at"),
                "comments": issue.get("comments"),
                "html_url": issue.get("html_url"),
            }
        )
    return pd.DataFrame(rows)


def flatten_pr_details(repo, data):
    """Convert PR detail records into a tabular DataFrame."""
    rows = []
    for detail in data:
        rows.append(
            {
                "repo": detail.get("repo"),
                "pr_number": detail.get("pr_number"),
                "additions": detail.get("additions"),
                "deletions": detail.get("deletions"),
                "changed_files": detail.get("changed_files"),
                "comments": detail.get("comments"),
                "review_comments": detail.get("review_comments"),
                "commits_count": detail.get("commits"),
            }
        )
    return pd.DataFrame(rows)


def load_and_save(folder, table_name, flatten_func):
    """Load each repo's newest JSON, flatten it, and replace table_name."""
    print(f"\nProcessing {table_name}...")
    all_dfs = []
    for repo in REPOS:
        data = load_latest_json(folder, repo)
        if data is not None:
            df = flatten_func(repo, data)
            all_dfs.append(df)

    if not all_dfs:
        print(f"  No data found for {table_name}, skipping.")
        return

    combined_df = pd.concat(all_dfs, ignore_index=True)

    # Drop with CASCADE first, since dbt views (stg_*) depend on these raw
    # tables - a plain DROP TABLE (which pandas does internally) fails if
    # anything depends on it. CASCADE removes the dependent views too;
    # we rebuild them by running `dbt run` again afterward.
    with engine.connect() as conn:
        conn.execute(text(f'DROP TABLE IF EXISTS "{table_name}" CASCADE'))
        conn.commit()

    combined_df.to_sql(table_name, engine, if_exists="replace", index=False)
    print(f"  Loaded {len(combined_df)} total rows into staging table '{table_name}'")


def main():
    """Load all raw GitHub JSON collections into PostgreSQL tables."""
    load_and_save("pull_requests", "raw_pull_requests", flatten_pull_requests)
    load_and_save("commits", "raw_commits", flatten_commits)
    load_and_save("reviews", "raw_reviews", flatten_reviews)
    load_and_save("issues", "raw_issues", flatten_issues)
    load_and_save("pr_details", "raw_pr_details", flatten_pr_details)
    print("\nAll raw tables loaded successfully.")


if __name__ == "__main__":
    main()
