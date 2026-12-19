#!/usr/bin/env python3
import json
import os

import networkx as nx
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine

load_dotenv()

DB_USER = os.getenv("WAREHOUSE_USER", "devuser")
DB_PASSWORD = os.getenv("WAREHOUSE_PASSWORD", "devpassword")
DB_NAME = os.getenv("WAREHOUSE_DB", "pr_risk_pipeline")
DB_HOST = os.getenv("WAREHOUSE_HOST", "localhost")
DB_PORT = os.getenv("WAREHOUSE_PORT", "5433")

engine = create_engine(
    f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)


def load_review_relationships():
    """
    Pull author -> reviewer relationships: for every PR, who wrote it and
    who reviewed it. This is the raw material for our collaboration graph.
    """
    query = """
        select
            fpr.repo,
            author.login as author_login,
            reviewer.login as reviewer_login
        from fact_pull_requests fpr
        join stg_reviews r on fpr.repo = r.repo and fpr.pr_number = r.pr_number
        join dim_contributor author on fpr.author_key = author.contributor_key
        join dim_contributor reviewer on r.reviewer_login = reviewer.login
        where author.login is not null
          and reviewer.login is not null
          and author.login != reviewer.login
          and author.is_bot = false
          and reviewer.is_bot = false
    """
    df = pd.read_sql(query, engine)
    return df


def build_graph_for_repo(df, repo):
    """Build an author-to-reviewer graph weighted by pair review frequency."""
    repo_df = df[df["repo"] == repo]

    G = nx.DiGraph()
    edge_counts = (
        repo_df.groupby(["author_login", "reviewer_login"]).size().reset_index(name="weight")
    )

    for _, row in edge_counts.iterrows():
        G.add_edge(row["author_login"], row["reviewer_login"], weight=row["weight"])

    return G


def analyze_network(G, repo_name):
    """Compute centrality metrics to find bottlenecks and key reviewers."""
    print(f"\n{'=' * 60}")
    print(f"NETWORK ANALYSIS: {repo_name}")
    print(f"{'=' * 60}")
    print(f"Contributors in network: {G.number_of_nodes()}")
    print(f"Review relationships (edges): {G.number_of_edges()}")

    if G.number_of_nodes() == 0:
        print("No data to analyze.")
        return

    # In-degree centrality: who receives the most "review requests" (i.e.,
    # how many distinct authors' PRs they review) - high value = potential bottleneck
    in_degree = dict(G.in_degree(weight="weight"))
    top_reviewers = sorted(in_degree.items(), key=lambda x: x[1], reverse=True)[:10]

    print("\nTop 10 reviewers by total reviews given (potential bottlenecks):")
    for reviewer, count in top_reviewers:
        pct_of_total = (count / sum(in_degree.values())) * 100 if sum(in_degree.values()) > 0 else 0
        print(f"  {reviewer}: {count} reviews ({pct_of_total:.1f}% of all reviews in this repo)")

    # Betweenness centrality: who sits "between" other contributors in the
    # review network - removing them would fragment collaboration paths
    nx.set_edge_attributes(
        G, {edge: 1 / data["weight"] for edge, data in G.edges.items()}, "distance"
    )
    betweenness = nx.betweenness_centrality(G, weight="distance")
    top_betweenness = sorted(betweenness.items(), key=lambda x: x[1], reverse=True)[:5]

    print("\nTop 5 contributors by betweenness centrality (key connectors):")
    for contributor, score in top_betweenness:
        print(f"  {contributor}: {score:.4f}")

    # Reviewer concentration, not a bus-factor claim.
    if top_reviewers:
        top_reviewer_pct = (top_reviewers[0][1] / sum(in_degree.values())) * 100
        cumulative = 0
        reviewers_needed = 0
        for _, count in top_reviewers:
            cumulative += count
            reviewers_needed += 1
            if cumulative >= sum(in_degree.values()) / 2:
                break
        print(
            f"\nTop-reviewer share: top reviewer ({top_reviewers[0][0]}) handles "
            f"{top_reviewer_pct:.1f}% of all reviews in this repo."
        )
        if top_reviewer_pct > 30:
            print("  -> HIGH CONCENTRATION RISK: this repo is heavily dependent on one reviewer.")
        elif top_reviewer_pct > 15:
            print("  -> MODERATE CONCENTRATION: some reliance on a small group of reviewers.")
        else:
            print("  -> HEALTHY DISTRIBUTION: reviews are spread across many contributors.")

    return {
        "repo": repo_name,
        "num_contributors": G.number_of_nodes(),
        "num_relationships": G.number_of_edges(),
        "top_reviewer_login": top_reviewers[0][0],
        "top_reviewer_share": top_reviewer_pct / 100,
        "reviewers_needed_for_50_percent": reviewers_needed,
        "top_reviewers": [[login, int(count)] for login, count in top_reviewers],
        "top_betweenness_contributors": [[login, float(score)] for login, score in top_betweenness],
    }


def main():
    """Build each repository review graph and write its network summary."""
    print("Loading review relationships from warehouse...")
    df = load_review_relationships()
    print(f"Loaded {len(df)} author-reviewer relationships.")

    repos = df["repo"].unique()
    results = []

    for repo in repos:
        G = build_graph_for_repo(df, repo)
        result = analyze_network(G, repo)
        if result:
            results.append(result)

    output_dir = os.path.join(os.path.dirname(__file__), "results")
    os.makedirs(output_dir, exist_ok=True)
    with open(os.path.join(output_dir, "network_summary.json"), "w", encoding="utf-8") as f:
        json.dump({item["repo"]: item for item in results}, f, indent=2)
    print(f"Wrote {output_dir}/network_summary.json")

    return results


if __name__ == "__main__":
    main()
