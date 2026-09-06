import os
import joblib
import pandas as pd
import streamlit as st
import plotly.express as px
from sqlalchemy import create_engine
from dotenv import load_dotenv
import chromadb
from sentence_transformers import SentenceTransformer
import requests

load_dotenv()

# --- Config ---
DB_USER = os.getenv("WAREHOUSE_USER", "devuser")
DB_PASSWORD = os.getenv("WAREHOUSE_PASSWORD", "devpassword")
DB_NAME = os.getenv("WAREHOUSE_DB", "pr_risk_pipeline")
DB_HOST = "localhost"
DB_PORT = "5433"
CHROMA_DIR = "../rag/chroma_db"
OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "llama3.2"
MODEL_PATH = "../ml/models/pr_risk_model.joblib"

st.set_page_config(page_title="PR Risk & Network Analytics", layout="wide")

engine = create_engine(f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}")


@st.cache_resource
def load_embedding_model():
    return SentenceTransformer("all-MiniLM-L6-v2")


@st.cache_resource
def load_chroma_collection():
    client = chromadb.PersistentClient(path=CHROMA_DIR)
    return client.get_or_create_collection(name="pr_risk_knowledge")


@st.cache_resource
def load_ml_model():
    data = joblib.load(MODEL_PATH)
    return data["model"], data["feature_cols"]


@st.cache_data(ttl=300)
def get_summary_metrics():
    query = """
        select
            repo,
            count(*) as total_prs,
            sum(case when was_merged then 1 else 0 end) as merged_prs,
            avg(hours_to_merge) filter (where hours_to_merge is not null) as avg_hours_to_merge,
            avg(comments) as avg_comments
        from fact_pull_requests
        group by repo
    """
    return pd.read_sql(query, engine)


@st.cache_data(ttl=300)
def get_pr_trend():
    query = """
        select
            date_trunc('month', created_at)::date as month,
            repo,
            count(*) as pr_count
        from fact_pull_requests
        group by 1, 2
        order by 1
    """
    return pd.read_sql(query, engine)


# --- Sidebar navigation ---
st.sidebar.title("PR Risk & Network Analytics")
page = st.sidebar.radio("Navigate", ["Overview", "Repo Comparison", "PR Risk Predictor", "Ask the Data (RAG)"])

# --- Page: Overview ---
if page == "Overview":
    st.title("Engineering Analytics Overview")
    st.caption("Real data from psf/requests, pallets/flask, and tiangolo/fastapi")

    metrics = get_summary_metrics()

    col1, col2, col3 = st.columns(3)
    col1.metric("Total PRs Analyzed", f"{metrics['total_prs'].sum():,}")
    col2.metric("Total Merged", f"{metrics['merged_prs'].sum():,}")
    col3.metric("Avg Hours to Merge", f"{metrics['avg_hours_to_merge'].mean():.1f}")

    st.subheader("PRs by Repository")
    fig = px.bar(metrics, x="repo", y="total_prs", color="repo", title="Total Pull Requests by Repo")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("PR Volume Over Time")
    trend = get_pr_trend()
    fig2 = px.line(trend, x="month", y="pr_count", color="repo", title="Monthly PR Volume")
    st.plotly_chart(fig2, use_container_width=True)

# --- Page: Repo Comparison ---
elif page == "Repo Comparison":
    st.title("Repository Comparison")
    metrics = get_summary_metrics()
    metrics["merge_rate"] = (metrics["merged_prs"] / metrics["total_prs"] * 100).round(1)

    st.dataframe(metrics, use_container_width=True)

    col1, col2 = st.columns(2)
    with col1:
        fig = px.bar(metrics, x="repo", y="merge_rate", color="repo", title="Merge Rate by Repo (%)")
        st.plotly_chart(fig, use_container_width=True)
    with col2:
        fig = px.bar(metrics, x="repo", y="avg_hours_to_merge", color="repo", title="Avg Hours to Merge by Repo")
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("Contributor Network Findings")
    st.markdown("""
    - **pallets/flask**: HIGH concentration risk — top reviewer (`davidism`) handles 33.3% of all reviews
    - **psf/requests**: MODERATE concentration — top 3 reviewers handle over 70% of reviews
    - **tiangolo/fastapi**: HEALTHY distribution — top reviewer handles only 7.5% of reviews across 1,746 contributors
    """)

# --- Page: PR Risk Predictor ---
elif page == "PR Risk Predictor":
    st.title("PR Risk Predictor")
    st.caption("Predict whether a hypothetical PR would merge quickly, based on our trained model (77.7% accuracy)")

    model, feature_cols = load_ml_model()

    col1, col2 = st.columns(2)
    with col1:
        repo = st.selectbox("Repository", ["psf/requests", "pallets/flask", "tiangolo/fastapi"])
        is_draft = st.checkbox("Is Draft PR?")
        is_first_pr = st.checkbox("Author's first PR to this repo?")
        title_length = st.slider("Title length (characters)", 5, 150, 40)
    with col2:
        changed_files = st.slider("Files changed", 1, 100, 5)
        total_lines_changed = st.slider("Total lines changed", 1, 2000, 100)
        comments = st.slider("Expected comments", 0, 50, 3)
        commits_count = st.slider("Number of commits", 1, 30, 3)

    if st.button("Predict"):
        input_data = {col: 0 for col in feature_cols}
        input_data["is_draft"] = int(is_draft)
        input_data["is_first_pr_by_author"] = int(is_first_pr)
        input_data["title_length"] = title_length
        input_data["changed_files"] = changed_files
        input_data["total_lines_changed"] = total_lines_changed
        input_data["comments"] = comments
        input_data["review_comments"] = 0
        input_data["commits_count"] = commits_count
        input_data["commits_per_file"] = commits_count / max(changed_files, 1)
        input_data["is_weekend"] = 0
        input_data["is_business_hours"] = 1
        input_data["author_is_bot"] = 0

        repo_col = f"repo_{repo}"
        if repo_col in input_data:
            input_data[repo_col] = 1

        input_df = pd.DataFrame([input_data])[feature_cols]
        prediction = model.predict(input_df)[0]
        probability = model.predict_proba(input_df)[0][1]

        if prediction == 1:
            st.success(f"Likely to merge FAST (within 48 hours) — confidence: {probability:.1%}")
        else:
            st.warning(f"Likely to take LONGER to merge — confidence: {(1-probability):.1%}")

# --- Page: Ask the Data (RAG) ---
elif page == "Ask the Data (RAG)":
    st.title("Ask the Data")
    st.caption("Ask a natural language question, answered using a local LLM (Ollama) grounded in real warehouse data")

    embedding_model = load_embedding_model()
    collection = load_chroma_collection()

    question = st.text_input("Your question:", placeholder="e.g. Which repo has the highest bus factor risk?")

    if st.button("Ask") and question:
        with st.spinner("Retrieving context and generating answer..."):
            question_embedding = embedding_model.encode([question]).tolist()
            results = collection.query(query_embeddings=question_embedding, n_results=8)
            semantic_matches = results["documents"][0]

            network_summaries = collection.get(
                ids=["network_summary_requests", "network_summary_flask", "network_summary_fastapi"]
            )["documents"]
            context_docs = network_summaries + [d for d in semantic_matches if d not in network_summaries]

            context_text = "\n".join(f"- {doc}" for doc in context_docs)
            prompt = f"""You are a helpful assistant answering questions about GitHub repository
activity based on real data. Use ONLY the context below to answer.

Context:
{context_text}

Question: {question}

Answer:"""

            response = requests.post(
                OLLAMA_URL,
                json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False},
                timeout=120,
            )
            answer = response.json()["response"]

        st.markdown("### Answer")
        st.write(answer)

        with st.expander("View retrieved context"):
            for doc in context_docs:
                st.text(doc)