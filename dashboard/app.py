#!/usr/bin/env python3
import json
import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import create_engine

load_dotenv()
ROOT = Path(__file__).resolve().parents[1]
DB_USER = os.getenv("WAREHOUSE_USER", "devuser")
DB_PASSWORD = os.getenv("WAREHOUSE_PASSWORD", "devpassword")
DB_NAME = os.getenv("WAREHOUSE_DB", "pr_risk_pipeline")
DB_HOST = os.getenv("WAREHOUSE_HOST", "localhost")
DB_PORT = os.getenv("WAREHOUSE_PORT", "5433")
engine = create_engine(
    f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)
MODEL_PATH = ROOT / "ml/models/pr_risk_model.joblib"
METRICS_PATH = ROOT / "ml/results/metrics.json"
NETWORK_PATH = ROOT / "network_analysis/results/network_summary.json"
st.set_page_config(page_title="PR Risk & Network Analytics", layout="wide")


@st.cache_resource
def load_ml_model():
    """Load the persisted risk model and its ordered feature names."""
    data = joblib.load(MODEL_PATH)
    return data["model"], data["feature_cols"]


@st.cache_data
def load_json(path):
    """Read and decode a JSON evidence file at path."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


@st.cache_data(ttl=300)
def summary():
    """Query repository-level PR totals, merges, and average merge time."""
    return pd.read_sql(
        "select repo,count(*) total_prs,"
        "sum(case when was_merged then 1 else 0 end) merged_prs,"
        "avg(hours_to_merge) avg_hours_to_merge "
        "from fact_pull_requests group by repo",
        engine,
    )


page = st.sidebar.radio(
    "Navigate", ["Overview", "Repo Comparison", "PR Risk Predictor", "Ask the Data (RAG)"]
)
if page == "Overview":
    st.title("Engineering Analytics Overview")
    m = summary()
    a, b, c = st.columns(3)
    a.metric("Total PRs", f"{m.total_prs.sum():,}")
    b.metric("Total merged", f"{m.merged_prs.sum():,}")
    c.metric("Avg hours to merge", f"{m.avg_hours_to_merge.mean():.1f}")
    st.dataframe(m, use_container_width=True)
elif page == "Repo Comparison":
    st.title("Repository Comparison")
    st.dataframe(summary(), use_container_width=True)
    if NETWORK_PATH.exists():
        for repo, item in load_json(NETWORK_PATH).items():
            st.write(
                f"**{repo}**: top reviewer share {item['top_reviewer_share']:.1%}; "
                f"{item['reviewers_needed_for_50_percent']} reviewer(s) account for 50% of reviews."
            )
elif page == "PR Risk Predictor":
    st.title("PR Risk Predictor")
    st.caption("Uses only information available when a PR opens; target is merged within 48 hours.")
    model, cols = load_ml_model()
    repo = st.selectbox("Repository", ["psf/requests", "pallets/flask", "tiangolo/fastapi"])
    draft = st.checkbox("Draft PR?")
    first = st.checkbox("Author's first PR?")
    title = st.slider("Title length", 5, 150, 40)
    files = st.slider("Files changed", 1, 100, 5)
    lines = st.slider("Total lines changed", 1, 2000, 100)
    add = st.slider("Lines added", 0, 2000, 50)
    delete = st.slider("Lines deleted", 0, 2000, 25)
    prior = st.number_input("Prior resolved PRs", 0, 1000, 0)
    rate = st.slider("Prior merge rate", 0.0, 1.0, 0.5)
    if st.button("Predict"):
        x = {col: 0 for col in cols}
        x.update(
            is_draft=int(draft),
            is_first_pr=int(first),
            title_length=title,
            log_changed_files=np.log1p(files),
            log_total_lines_changed=np.log1p(lines),
            log_additions=np.log1p(add),
            log_deletions=np.log1p(delete),
            author_prior_pr_count_in_repo=prior,
            author_prior_merge_rate=rate,
            created_day_of_week=2,
            created_hour=12,
            is_weekend=0,
            author_is_bot=0,
        )
        x[f"repo_{repo}"] = 1 if f"repo_{repo}" in x else 0
        p = model.predict(pd.DataFrame([x])[cols])[0]
        prob = model.predict_proba(pd.DataFrame([x])[cols])[0, 1]
        st.write(
            f"Prediction: {'merged within 48 hours' if p else 'not merged within 48 hours'}; "
            f"confidence {prob if p else 1-prob:.1%}"
        )
    if METRICS_PATH.exists():
        m = load_json(METRICS_PATH)["models"]["gradient_boosting"]
        st.caption(
            f"Test accuracy {m['accuracy']:.1%}; ROC-AUC {m['roc_auc']:.3f}; F1 {m['f1']:.3f}"
        )
else:
    st.title("Ask the Data (RAG)")
    st.info(
        "The RAG interface remains available through rag/query.py. "
        "Build the local index before using this page."
    )
