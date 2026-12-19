#!/usr/bin/env python3
"""Leakage-safe PR features and target construction."""

import os

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine

load_dotenv()
TARGET = "merged_within_48h"
FORBIDDEN_FEATURES = {
    "comments",
    "review_comments",
    "commits_count",
    "commits_per_file",
    "hours_to_merge",
    "state",
    "merged_at",
    "closed_at",
    "was_merged",
}
DB_USER = os.getenv("WAREHOUSE_USER", "devuser")
DB_PASSWORD = os.getenv("WAREHOUSE_PASSWORD", "devpassword")
DB_NAME = os.getenv("WAREHOUSE_DB", "pr_risk_pipeline")
DB_HOST = os.getenv("WAREHOUSE_HOST", "localhost")
DB_PORT = os.getenv("WAREHOUSE_PORT", "5433")


def get_engine():
    """Create a SQLAlchemy engine for the configured warehouse."""
    return create_engine(
        f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    )


def load_pr_features():
    """Load raw PR-opening fields; author history is deliberately computed in pandas."""
    query = """
    select f.repo, f.pr_number, f.title, f.draft, f.created_at, f.state,
           f.closed_at, f.merged_at, f.was_merged, f.hours_to_merge,
           f.additions, f.deletions, f.changed_files, f.total_lines_changed,
           f.comments, f.review_comments, f.commits_count,
           coalesce(c.is_bot, false) as author_is_bot, c.login as author_login,
           extract(dow from f.created_at) as created_day_of_week,
           extract(hour from f.created_at) as created_hour,
           length(coalesce(f.title, '')) as title_length
    from fact_pull_requests f
    left join dim_contributor c on f.author_key = c.contributor_key
    where f.created_at is not null
    order by f.created_at, f.repo, f.pr_number
    """
    return pd.read_sql(query, get_engine())


def add_author_history(df):
    """Add history known at opening time only.

    A prior PR qualifies only when it was opened earlier in the same repo by the
    same author and its resolution timestamp (merge, otherwise close) is
    strictly before the current PR's creation timestamp.
    """
    out = df.copy()
    out["created_at"] = pd.to_datetime(out["created_at"], utc=True, errors="coerce")
    out["merged_at"] = pd.to_datetime(out["merged_at"], utc=True, errors="coerce")
    out["closed_at"] = pd.to_datetime(out["closed_at"], utc=True, errors="coerce")
    out["_resolution_at"] = out["merged_at"].where(out["merged_at"].notna(), out["closed_at"])
    out["author_prior_pr_count_in_repo"] = 0
    out["author_prior_merge_rate"] = 0.5
    out["is_first_pr"] = 1

    if "author_login" not in out:
        out["author_login"] = pd.NA
    out["_history_author"] = out["author_login"].astype("object")
    missing = out["_history_author"].isna()
    out.loc[missing, "_history_author"] = [f"__missing_author_{i}" for i in out.index[missing]]
    group_cols = ["repo", "_history_author"]
    for _, group in out.groupby(group_cols, dropna=False, sort=False):
        ordered = group.sort_values(["created_at", "pr_number"], kind="mergesort")
        resolved_ns = []
        resolved_merged = []
        for idx, row in ordered.iterrows():
            current_ns = row["created_at"].value
            if pd.isna(current_ns):
                continue
            eligible = [i for i, value in enumerate(resolved_ns) if value < current_ns]
            count = len(eligible)
            out.at[idx, "author_prior_pr_count_in_repo"] = count
            if count:
                out.at[idx, "author_prior_merge_rate"] = float(
                    np.mean([resolved_merged[i] for i in eligible])
                )
                out.at[idx, "is_first_pr"] = 0
            resolution = row["_resolution_at"]
            if pd.notna(resolution) and resolution.value > row["created_at"].value:
                insert_at = np.searchsorted(resolved_ns, resolution.value)
                resolved_ns.insert(insert_at, resolution.value)
                resolved_merged.insert(insert_at, int(pd.notna(row["merged_at"])))
    return out.drop(columns=["_resolution_at", "_history_author"])


def engineer_features(df):
    """Build the eligible target and opening-time feature matrix from df."""
    df = add_author_history(df)
    eligible = df[df["merged_at"].notna() | df["closed_at"].notna()].copy()
    eligible[TARGET] = (
        (eligible["merged_at"].notna()) & (eligible["hours_to_merge"] <= 48)
    ).astype(int)
    eligible["is_draft"] = eligible["draft"].fillna(False).astype(int)
    eligible["author_is_bot"] = eligible["author_is_bot"].fillna(False).astype(int)
    eligible["created_day_of_week"] = eligible["created_day_of_week"].fillna(0).astype(int)
    eligible["created_hour"] = eligible["created_hour"].fillna(0).astype(int)
    eligible["is_weekend"] = eligible["created_day_of_week"].isin([0, 6]).astype(int)
    eligible["author_prior_pr_count_in_repo"] = eligible["author_prior_pr_count_in_repo"].fillna(0)
    eligible["author_prior_merge_rate"] = eligible["author_prior_merge_rate"].fillna(0.5)
    eligible["is_first_pr"] = eligible["is_first_pr"].fillna(1).astype(int)
    for col in ["additions", "deletions", "changed_files", "total_lines_changed", "title_length"]:
        eligible[col] = eligible[col].fillna(0)
    for col in ["additions", "deletions", "changed_files", "total_lines_changed"]:
        eligible[f"log_{col}"] = np.log1p(eligible[col].clip(lower=0))
    repo_dummies = pd.get_dummies(eligible["repo"], prefix="repo", dtype=int)
    eligible = pd.concat([eligible, repo_dummies], axis=1)
    feature_cols = [
        "is_draft",
        "title_length",
        "log_additions",
        "log_deletions",
        "log_changed_files",
        "log_total_lines_changed",
        "created_day_of_week",
        "created_hour",
        "is_weekend",
        "author_is_bot",
        "author_prior_pr_count_in_repo",
        "author_prior_merge_rate",
        "is_first_pr",
    ] + list(repo_dummies.columns)
    forbidden = FORBIDDEN_FEATURES.intersection(feature_cols)
    if forbidden:
        raise AssertionError(f"Forbidden features present: {sorted(forbidden)}")
    return eligible, feature_cols


def time_split(df, test_fraction=0.2):
    """Sort df chronologically and return its oldest train and newest test partitions."""
    ordered = df.sort_values("created_at").reset_index(drop=True)
    cut = int(len(ordered) * (1 - test_fraction))
    return ordered.iloc[:cut].copy(), ordered.iloc[cut:].copy()


if __name__ == "__main__":
    raw = load_pr_features()
    engineered, cols = engineer_features(raw)
    print(f"Excluded open PRs: {len(raw) - len(engineered)}")
    print(f"Eligible PRs: {len(engineered)}; features: {cols}")
