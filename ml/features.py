import os
import pandas as pd
from sqlalchemy import create_engine
from dotenv import load_dotenv

load_dotenv()

DB_USER = os.getenv("WAREHOUSE_USER", "devuser")
DB_PASSWORD = os.getenv("WAREHOUSE_PASSWORD", "devpassword")
DB_NAME = os.getenv("WAREHOUSE_DB", "pr_risk_pipeline")
DB_HOST = "localhost"
DB_PORT = "5433"

engine = create_engine(f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}")


def load_pr_features():
    """
    Pull PR data plus engineered features that could predict merge risk,
    now including PR size and engagement signals from GitHub's PR detail endpoint.
    """
    query = """
        select
            f.repo,
            f.pr_number,
            f.title,
            f.draft,
            f.created_at,
            f.was_merged,
            f.hours_to_merge,
            f.additions,
            f.deletions,
            f.changed_files,
            f.total_lines_changed,
            f.comments,
            f.review_comments,
            f.commits_count,
            c.is_bot as author_is_bot,
            extract(dow from f.created_at) as created_day_of_week,
            extract(hour from f.created_at) as created_hour,
            length(f.title) as title_length
        from fact_pull_requests f
        left join dim_contributor c on f.author_key = c.contributor_key
        where f.created_at is not null
    """
    df = pd.read_sql(query, engine)
    return df


def engineer_features(df):
    """Turn raw columns into model-ready features."""
    df = df.copy()

    # Target: did this PR get merged within 48 hours?
    df["merged_fast"] = (
        (df["was_merged"] == True) & (df["hours_to_merge"] <= 48)
    ).astype(int)

    df["is_draft"] = df["draft"].fillna(False).astype(int)
    df["author_is_bot"] = df["author_is_bot"].fillna(False).astype(int)
    df["is_weekend"] = df["created_day_of_week"].isin([0, 6]).astype(int)

    # Fill missing PR size/engagement metrics with 0 (a small number of PRs
    # were skipped during ingestion due to a rate-limit blip)
    for col in ["additions", "deletions", "changed_files", "total_lines_changed",
                "comments", "review_comments", "commits_count"]:
        df[col] = df[col].fillna(0)

    repo_dummies = pd.get_dummies(df["repo"], prefix="repo")
    df = pd.concat([df, repo_dummies], axis=1)

    feature_cols = [
        "is_draft",
        "author_is_bot",
        "is_weekend",
        "created_hour",
        "title_length",
        "changed_files",
        "total_lines_changed",
        "comments",
        "review_comments",
        "commits_count",
    ] + list(repo_dummies.columns)

    return df, feature_cols


if __name__ == "__main__":
    df = load_pr_features()
    print(f"Loaded {len(df)} pull requests with features.")
    df, feature_cols = engineer_features(df)
    print(f"Feature columns: {feature_cols}")
    print(f"\nTarget distribution (merged_fast):\n{df['merged_fast'].value_counts()}")