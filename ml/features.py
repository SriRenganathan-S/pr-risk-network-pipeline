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
    query = """
        with pr_with_author_history as (
            select
                f.*,
                c.is_bot as author_is_bot,
                c.login as author_login,
                row_number() over (
                    partition by f.repo, c.login
                    order by f.created_at
                ) as author_pr_sequence_in_repo
            from fact_pull_requests f
            left join dim_contributor c on f.author_key = c.contributor_key
            where f.created_at is not null
        )
        select
            repo,
            pr_number,
            title,
            draft,
            created_at,
            was_merged,
            hours_to_merge,
            additions,
            deletions,
            changed_files,
            total_lines_changed,
            comments,
            review_comments,
            commits_count,
            author_is_bot,
            extract(dow from created_at) as created_day_of_week,
            extract(hour from created_at) as created_hour,
            length(title) as title_length,
            case when author_pr_sequence_in_repo = 1 then 1 else 0 end as is_first_pr_by_author
        from pr_with_author_history
    """
    df = pd.read_sql(query, engine)
    return df


def engineer_features(df):
    df = df.copy()

    df["merged_fast"] = ((df["was_merged"] == True) & (df["hours_to_merge"] <= 48)).astype(int)

    df["is_draft"] = df["draft"].fillna(False).astype(int)
    df["author_is_bot"] = df["author_is_bot"].fillna(False).astype(int)
    df["is_weekend"] = df["created_day_of_week"].isin([0, 6]).astype(int)
    df["is_business_hours"] = df["created_hour"].between(9, 17).astype(int)

    for col in ["additions", "deletions", "changed_files", "total_lines_changed",
                "comments", "review_comments", "commits_count"]:
        df[col] = df[col].fillna(0)

    df["commits_per_file"] = df["commits_count"] / df["changed_files"].replace(0, 1)

    repo_dummies = pd.get_dummies(df["repo"], prefix="repo")
    df = pd.concat([df, repo_dummies], axis=1)

    feature_cols = [
        "is_draft",
        "author_is_bot",
        "is_weekend",
        "is_business_hours",
        "title_length",
        "changed_files",
        "total_lines_changed",
        "comments",
        "review_comments",
        "commits_count",
        "commits_per_file",
        "is_first_pr_by_author",
    ] + list(repo_dummies.columns)

    return df, feature_cols


if __name__ == "__main__":
    df = load_pr_features()
    print(f"Loaded {len(df)} pull requests with features.")
    df, feature_cols = engineer_features(df)
    print(f"Feature columns: {feature_cols}")
    print(f"\nTarget distribution (merged_fast):\n{df['merged_fast'].value_counts()}")