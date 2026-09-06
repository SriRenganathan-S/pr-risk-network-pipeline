# Predictive PR Risk & Contributor Network Analytics Pipeline

An end-to-end data engineering project that ingests real GitHub activity data
from three popular open-source repositories, models it into a proper analytics
warehouse, predicts pull request risk using machine learning, analyzes the
contributor network to uncover collaboration bottlenecks, and exposes insights
through a natural-language query interface and an interactive dashboard.

**Repos analyzed:** `psf/requests`, `pallets/flask`, `tiangolo/fastapi`
**Data scale:** 12,301 pull requests, 19,763 commits, 11,407 reviews, 10,486 issues

## Architecture

```mermaid
graph TD
    A[GitHub REST API] -->|Python ingestion scripts| B[Raw JSON files]
    B -->|pandas + SQLAlchemy| C[(Postgres: raw tables)]
    C -->|dbt| D[Staging views]
    D --> E[Star Schema: fact_pull_requests, fact_commits]
    D --> F[Dimensions: dim_repo, dim_contributor, dim_date]
    E --> G[scikit-learn: PR Risk Model]
    E --> H[NetworkX: Contributor Network Analysis]
    E --> I[Chroma + Ollama: RAG Query System]
    G --> J[Streamlit Dashboard]
    H --> J
    I --> J
```

## Key Results

- **Ingestion:** Built a rate-limit-aware, incrementally checkpointed pipeline handling GitHub's main and secondary rate limits, pagination, and network retries across 50,000+ API calls.
- **Data Warehouse:** Modeled a proper dimensional star schema in Postgres using dbt (3 dimension tables, 2 fact tables, 4 staging views).
- **Machine Learning:** Trained a Gradient Boosting model to predict PR merge risk, iterating from 62% to 71% to **77.7% accuracy** through feature engineering (PR size, engagement signals, author history) and hyperparameter tuning. Top predictive features: comment count, first-time contributor status, and PR size.
- **Network Analysis:** Used graph centrality metrics (in-degree, betweenness) to quantify "bus factor" risk. Found that `pallets/flask` has high review concentration (33.3% of reviews handled by one contributor) while `tiangolo/fastapi` has a healthy, distributed review culture (top reviewer handles only 7.5%).
- **GenAI Layer:** Built a fully local RAG system (Chroma vector store plus Ollama-hosted Llama 3.2) that answers natural language questions grounded in real warehouse data and network analysis findings, with no paid API required.
- **Dashboard:** Interactive Streamlit app with live metrics, repo comparisons, an ML-powered PR risk predictor, and a natural language query interface.

## Tech Stack

**Languages:** Python, SQL
**Data Engineering:** GitHub REST API, pandas, SQLAlchemy, dbt, PostgreSQL
**Infrastructure:** Docker, Docker Compose, MinIO (S3-compatible storage), pgAdmin
**Machine Learning:** scikit-learn (Gradient Boosting, GridSearchCV)
**Graph Analysis:** NetworkX
**GenAI:** ChromaDB (vector store), Sentence-Transformers (embeddings), Ollama (local LLM inference)
**Visualization:** Streamlit, Plotly

## Project Structure

```
pr-risk-network-pipeline/
├── docker-compose.yml          # Postgres, MinIO, pgAdmin, Ollama
├── ingestion/                  # GitHub API ingestion scripts
├── pr_risk_dbt/                # dbt star schema models
├── ml/                         # Feature engineering + model training
├── network_analysis/           # Contributor network / bus factor analysis
├── rag/                        # Vector index + RAG query system
└── dashboard/                  # Streamlit application
```

## Running Locally

1. `docker-compose up -d` starts Postgres, MinIO, pgAdmin, and Ollama
2. `docker exec -it pr_risk_ollama ollama pull llama3.2` downloads the local LLM
3. Run ingestion scripts in `ingestion/` to pull GitHub data (requires a GitHub personal access token in `.env`)
4. `cd pr_risk_dbt && dbt run` builds the warehouse
5. `cd ml && python train_model.py` trains the risk model
6. `cd network_analysis && python build_network.py` runs network analysis
7. `cd rag && python build_index.py` builds the vector index
8. `cd dashboard && streamlit run app.py` launches the dashboard

## Status

Complete