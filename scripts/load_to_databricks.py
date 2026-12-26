#!/usr/bin/env python3
"""Copy the five PostgreSQL raw tables to Databricks through a UC volume."""

from pathlib import Path
import os
import re
import tempfile

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from databricks import sql

load_dotenv()

TABLES = [
    "raw_pull_requests",
    "raw_commits",
    "raw_reviews",
    "raw_issues",
    "raw_pr_details",
]


def setting(name, default):
    value = os.getenv(name)
    return value.strip() if value and value.strip() else default


CATALOG = setting("DATABRICKS_CATALOG", "workspace")
DBT_SCHEMA = setting("DATABRICKS_SCHEMA", "pr_risk_dbt")
RAW_SCHEMA = setting("DATABRICKS_RAW_SCHEMA", "pr_risk_raw")
VOLUME = "raw_ingest"


def identifier(value: str) -> str:
    """Allow only simple Unity Catalog identifiers supplied by configuration."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise ValueError("Databricks catalog/schema contains an unsafe identifier")
    return f"`{value}`"


def postgres_engine():
    return create_engine(
        "postgresql+psycopg2://"
        f"{os.getenv('WAREHOUSE_USER', 'devuser')}:{os.getenv('WAREHOUSE_PASSWORD', 'devpassword')}@"
        f"{os.getenv('WAREHOUSE_HOST', 'localhost')}:{os.getenv('WAREHOUSE_PORT', '5433')}/"
        f"{os.getenv('WAREHOUSE_DB', 'pr_risk_pipeline')}"
    )


def databricks_connection(staging_path):
    return sql.connect(
        server_hostname=os.environ["DATABRICKS_HOST"].replace("https://", ""),
        http_path=os.environ["DATABRICKS_HTTP_PATH"],
        access_token=os.environ["DATABRICKS_TOKEN"],
        staging_allowed_local_path=[str(staging_path)],
    )


def main():
    pg = postgres_engine()
    catalog = identifier(CATALOG)
    schema = identifier(RAW_SCHEMA)
    volume_path = f"/Volumes/{CATALOG}/{RAW_SCHEMA}/{VOLUME}"
    with tempfile.TemporaryDirectory(prefix="pr-risk-databricks-", dir=Path.cwd()) as temp_dir:
        dbx = databricks_connection(temp_dir)
        try:
            cur = dbx.cursor()
            cur.execute(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{schema}")
            cur.execute(f"CREATE VOLUME IF NOT EXISTS {catalog}.{schema}.`{VOLUME}`")
            for table in TABLES:
                with pg.connect() as connection:
                    frame = pd.read_sql_query(
                        text(f'SELECT * FROM "{table}"'), connection
                    )
                parquet = Path(temp_dir) / f"{table}.parquet"
                frame.to_parquet(parquet, index=False)
                destination = f"{volume_path}/{table}.parquet"
                with parquet.open("rb") as stream:
                    cur.execute(
                        f"PUT '__input_stream__' INTO '{destination}' OVERWRITE",
                        input_stream=stream,
                    )
                cur.execute(f"DROP TABLE IF EXISTS {catalog}.{schema}.`{table}`")
                cur.execute(
                    f"CREATE TABLE {catalog}.{schema}.`{table}` AS "
                    f"SELECT * FROM parquet.`{destination}`"
                )
                print(f"loaded {table}: {len(frame)} rows")
            cur.close()
        finally:
            dbx.close()


if __name__ == "__main__":
    main()
