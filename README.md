# Predictive PR Risk & Contributor Network Analytics

This project ingests GitHub pull-request activity for `psf/requests`, `pallets/flask`, and `tiangolo/fastapi`, builds a PostgreSQL/dbt star schema, estimates the association between opening-time PR attributes and merging within 48 hours, and analyzes reviewer collaboration networks. The dashboard and RAG layer remain local-first.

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

## Key results

The section below is rendered from committed result files by `scripts/render_results.py`; no metrics are typed into this README.

<!-- RESULTS_START -->

- Eligible PRs: 12131; excluded open PRs: 170.
- Test range: 2025-06-04 02:24:04+00:00 to 2026-09-05 02:10:39+00:00.

| Model | Accuracy | F1 | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|
| Majority baseline | 0.6881 | 0.0000 | 0.5000 | 0.3119 |
| Logistic regression | 0.8694 | 0.7972 | 0.9240 | 0.8477 |
| Gradient boosting | 0.8603 | 0.7563 | 0.8984 | 0.8101 |
| Leaky comparison | 0.7837 | 0.5478 | 0.8808 | 0.7497 |

### Network evidence

- `psf/requests`: top reviewer share 0.2725; reviewers needed for 50%: 2.
- `pallets/flask`: top reviewer share 0.3328; reviewers needed for 50%: 2.
- `tiangolo/fastapi`: top reviewer share 0.0751; reviewers needed for 50%: 10.

<!-- RESULTS_END -->

## Statistical interpretation

`ml/analysis_stats.py` writes logistic-regression odds ratios with confidence intervals and Kaplan–Meier/Cox results. These are observational associations, not causal effects. Survival analysis censors closed-unmerged PRs at close time and open PRs at the latest observed timestamp; competing risks are not modeled.

## Lessons and limitations

- Post-opening comments, review comments, and commit counts were leakage and are excluded from the clean model. A labeled leaky comparison is retained only as evidence.
- The split is chronological: the oldest 80% is training data and the newest 20% is the one-time test set. Model selection uses time-series cross-validation on training data only.
- Only three repositories are represented. PR size is the final recorded size and can change after opening. The 48-hour threshold is a project choice.
- The results describe associations in this dataset; they do not establish causation.

## Reproduce

1. Copy `.env.example` to `.env` and start Docker Desktop.
2. Run `make up`, `make dbt`, `make train`, `make stats`, and `make network`.
3. Run `make test` and then `py -3.11 scripts/render_results.py`.
4. Launch the dashboard with `cd dashboard; streamlit run app.py`.

Generated evidence is committed under `ml/results/` and `network_analysis/results/`. Model binaries, raw data, `.env`, dbt targets, and the local RAG store remain ignored.
