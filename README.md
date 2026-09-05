# Predictive PR Risk & Contributor Network Analytics Pipeline

An end-to-end data engineering project that ingests real GitHub activity data
(commits, pull requests, reviews, issues), models it into a proper analytics
warehouse, predicts pull request risk using machine learning, analyzes the
contributor network to find collaboration bottlenecks, and exposes insights
through a natural-language query interface and dashboard.

## Architecture
1. **Ingestion** — Python scripts pull data from the GitHub API (incremental, rate-limit aware)
2. **Orchestration** — Apache Airflow schedules ingestion runs
3. **Storage** — Raw data lands in MinIO (S3-compatible data lake)
4. **Transformation** — dbt models a star-schema warehouse in Postgres
5. **Machine Learning** — scikit-learn model predicts PR risk (merge time / abandonment likelihood)
6. **Network Analysis** — NetworkX analyzes contributor/reviewer relationships to find bottlenecks
7. **GenAI Layer** — RAG system to answer natural language questions over the warehouse data
8. **Dashboard** — Streamlit app visualizing metrics and predictions

## Tech Stack
Python, Apache Airflow, dbt, PostgreSQL, MinIO, scikit-learn, NetworkX, Streamlit, Docker

## Status
🚧 Work in progress