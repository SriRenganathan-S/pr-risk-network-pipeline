"""Leakage-safe PR features and target construction."""
import os
import numpy as np
import pandas as pd
from sqlalchemy import create_engine
from dotenv import load_dotenv

load_dotenv()
TARGET = "merged_within_48h"
FORBIDDEN_FEATURES = {"comments", "review_comments", "commits_count", "commits_per_file", "hours_to_merge", "state", "merged_at", "closed_at", "was_merged"}
DB_USER = os.getenv("WAREHOUSE_USER", "devuser")
DB_PASSWORD = os.getenv("WAREHOUSE_PASSWORD", "devpassword")
DB_NAME = os.getenv("WAREHOUSE_DB", "pr_risk_pipeline")
DB_HOST = os.getenv("WAREHOUSE_HOST", "localhost")
DB_PORT = os.getenv("WAREHOUSE_PORT", "5433")

def get_engine():
    return create_engine(f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}")

def load_pr_features():
    query = """
    select f.repo, f.pr_number, f.title, f.draft, f.created_at, f.state,
           f.closed_at, f.merged_at, f.was_merged, f.hours_to_merge,
           f.additions, f.deletions, f.changed_files, f.total_lines_changed,
           f.comments, f.review_comments, f.commits_count,
           coalesce(c.is_bot, false) as author_is_bot, c.login as author_login,
           extract(dow from f.created_at) as created_day_of_week,
           extract(hour from f.created_at) as created_hour,
           length(coalesce(f.title, '')) as title_length,
           coalesce(h.author_prior_pr_count_in_repo, 0) as author_prior_pr_count_in_repo,
           coalesce(h.author_prior_merge_rate, 0.5) as author_prior_merge_rate
    from fact_pull_requests f
    left join dim_contributor c on f.author_key = c.contributor_key
    left join lateral (
      select count(*)::int as author_prior_pr_count_in_repo,
             avg(case when prior.merged_at is not null then 1.0 else 0.0 end) as author_prior_merge_rate
      from fact_pull_requests prior
      left join dim_contributor pc on prior.author_key = pc.contributor_key
      where prior.repo = f.repo and pc.login = c.login and prior.created_at < f.created_at
        and (prior.merged_at is not null or prior.closed_at is not null)
    ) h on true
    where f.created_at is not null order by f.created_at, f.repo, f.pr_number
    """
    return pd.read_sql(query, get_engine())

def engineer_features(df):
    df = df.copy()
    for col in ["created_at", "closed_at", "merged_at"]:
        if col in df: df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")
    eligible = df[df["merged_at"].notna() | df["closed_at"].notna()].copy()
    eligible[TARGET] = ((eligible["merged_at"].notna()) & (eligible["hours_to_merge"] <= 48)).astype(int)
    eligible["is_draft"] = eligible["draft"].fillna(False).astype(int)
    eligible["author_is_bot"] = eligible["author_is_bot"].fillna(False).astype(int)
    eligible["created_day_of_week"] = eligible["created_day_of_week"].fillna(0).astype(int)
    eligible["created_hour"] = eligible["created_hour"].fillna(0).astype(int)
    eligible["is_weekend"] = eligible["created_day_of_week"].isin([0, 6]).astype(int)
    eligible["is_first_pr"] = (eligible["author_prior_pr_count_in_repo"].fillna(0) == 0).astype(int)
    eligible["author_prior_pr_count_in_repo"] = eligible["author_prior_pr_count_in_repo"].fillna(0)
    eligible["author_prior_merge_rate"] = eligible["author_prior_merge_rate"].fillna(0.5)
    for col in ["additions", "deletions", "changed_files", "total_lines_changed", "title_length"]: eligible[col] = eligible[col].fillna(0)
    for col in ["additions", "deletions", "changed_files", "total_lines_changed"]: eligible[f"log_{col}"] = np.log1p(eligible[col].clip(lower=0))
    repo_dummies = pd.get_dummies(eligible["repo"], prefix="repo", dtype=int)
    eligible = pd.concat([eligible, repo_dummies], axis=1)
    feature_cols = ["is_draft", "title_length", "log_additions", "log_deletions", "log_changed_files", "log_total_lines_changed", "created_day_of_week", "created_hour", "is_weekend", "author_is_bot", "author_prior_pr_count_in_repo", "author_prior_merge_rate", "is_first_pr"] + list(repo_dummies.columns)
    forbidden = FORBIDDEN_FEATURES.intersection(feature_cols)
    if forbidden: raise AssertionError(f"Forbidden features present: {sorted(forbidden)}")
    return eligible, feature_cols

def time_split(df, test_fraction=0.2):
    ordered = df.sort_values("created_at").reset_index(drop=True)
    cut = int(len(ordered) * (1 - test_fraction))
    return ordered.iloc[:cut].copy(), ordered.iloc[cut:].copy()

if __name__ == "__main__":
    raw = load_pr_features(); engineered, cols = engineer_features(raw)
    print(f"Excluded open PRs: {len(raw) - len(engineered)}")
    print(f"Eligible PRs: {len(engineered)}; features: {cols}")
