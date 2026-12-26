#!/usr/bin/env python3
"""Compare PostgreSQL and Databricks row-level aggregate results."""

import json
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from databricks import sql

load_dotenv()

TABLES = [
    "raw_pull_requests", "raw_commits", "raw_reviews", "raw_issues", "raw_pr_details",
    "stg_pull_requests", "stg_commits", "stg_reviews", "stg_issues", "stg_pr_details",
    "dim_contributor", "dim_date", "dim_repo", "fact_commits", "fact_pull_requests",
]


def setting(name, default):
    value = os.getenv(name)
    return value.strip() if value and value.strip() else default


def pg_engine():
    return create_engine(
        "postgresql+psycopg2://"
        f"{os.getenv('WAREHOUSE_USER', 'devuser')}:{os.getenv('WAREHOUSE_PASSWORD', 'devpassword')}@"
        f"{os.getenv('WAREHOUSE_HOST', 'localhost')}:{os.getenv('WAREHOUSE_PORT', '5433')}/"
        f"{os.getenv('WAREHOUSE_DB', 'pr_risk_pipeline')}"
    )


def dbx_connection():
    return sql.connect(
        server_hostname=os.environ["DATABRICKS_HOST"].replace("https://", ""),
        http_path=os.environ["DATABRICKS_HTTP_PATH"],
        access_token=os.environ["DATABRICKS_TOKEN"],
    )


def one(cur, query):
    result = cur.execute(text(query) if hasattr(cur, "dialect") else query)
    return result.fetchone()[0] if hasattr(result, "fetchone") else cur.fetchone()[0]


def aggregates(cur, model_prefix="", raw_prefix=None):
    raw_prefix = model_prefix if raw_prefix is None else raw_prefix
    def table(name):
        return f"{raw_prefix if name.startswith('raw_') else model_prefix}{name}"
    counts = {name: one(cur, f"select count(*) from {table(name)}") for name in TABLES}
    merged = one(cur, f"select count(*) from {table('fact_pull_requests')} where was_merged")
    average = one(cur, f"select avg(hours_to_merge) from {table('fact_pull_requests')} where hours_to_merge is not null")
    day_query = (
        f"select d.day_of_week, count(*) from {table('fact_pull_requests')} f "
        f"left join {table('dim_date')} d on f.created_date_key = d.date_key "
        "group by 1 order by 1"
    )
    result = cur.execute(text(day_query) if hasattr(cur, "dialect") else day_query)
    rows = result.fetchall() if hasattr(result, "fetchall") else cur.fetchall()
    day_counts = {str(row[0]): row[1] for row in rows}
    return {"row_counts": counts, "merged_pr_count": merged, "average_hours_to_merge": average, "day_of_week_counts": day_counts}


def main():
    catalog = setting("DATABRICKS_CATALOG", "workspace")
    schema = setting("DATABRICKS_SCHEMA", "pr_risk_dbt")
    raw_schema = setting("DATABRICKS_RAW_SCHEMA", "pr_risk_raw")
    with pg_engine().connect() as pg:
        pg_result = aggregates(pg)
    dbx = dbx_connection()
    cur = dbx.cursor()
    try:
        cur.execute(f"USE CATALOG `{catalog}`")
        cur.execute(f"USE SCHEMA `{schema}`")
        dbx_result = aggregates(
            cur,
            model_prefix=f"`{catalog}`.`{schema}`.",
            raw_prefix=f"`{catalog}`.`{raw_schema}`.",
        )
    finally:
        cur.close()
        dbx.close()

    rows = []
    for table in TABLES:
        left, right = pg_result["row_counts"][table], dbx_result["row_counts"][table]
        rows.append((table, left, right, left == right))
    print("| Metric | PostgreSQL | Databricks | Same |")
    print("|---|---:|---:|:---:|")
    for table, left, right, same in rows:
        print(f"| rows: `{table}` | {left} | {right} | {'yes' if same else 'NO'} |")
    for label, key in [("merged PR count", "merged_pr_count"), ("average hours to merge", "average_hours_to_merge")]:
        left, right = pg_result[key], dbx_result[key]
        same = left == right if key == "merged_pr_count" else abs(float(left or 0) - float(right or 0)) < 1e-9
        print(f"| {label} | {left} | {right} | {'yes' if same else 'NO'} |")
    same_merged = pg_result["merged_pr_count"] == dbx_result["merged_pr_count"]
    average_delta = abs(
        float(pg_result["average_hours_to_merge"] or 0)
        - float(dbx_result["average_hours_to_merge"] or 0)
    )
    same_average = average_delta <= 1e-9
    same_days = pg_result["day_of_week_counts"] == dbx_result["day_of_week_counts"]
    print(f"| day_of_week counts | {pg_result['day_of_week_counts']} | {dbx_result['day_of_week_counts']} | {'yes' if same_days else 'NO'} |")
    output = {
        "postgres": pg_result,
        "databricks": dbx_result,
        "all_equal": all(r[3] for r in rows) and same_merged and same_average and same_days,
    }
    Path("databricks_comparison.json").write_text(json.dumps(output, indent=2, default=str), encoding="utf-8")
    raise SystemExit(0 if output["all_equal"] else 1)


if __name__ == "__main__":
    main()
