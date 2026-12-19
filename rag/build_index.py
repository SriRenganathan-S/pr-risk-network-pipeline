#!/usr/bin/env python3
import os

import chromadb
import pandas as pd
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer
from sqlalchemy import create_engine

load_dotenv()

DB_USER = os.getenv("WAREHOUSE_USER", "devuser")
DB_PASSWORD = os.getenv("WAREHOUSE_PASSWORD", "devpassword")
DB_NAME = os.getenv("WAREHOUSE_DB", "pr_risk_pipeline")
DB_HOST = "localhost"
DB_PORT = "5433"

engine = create_engine(
    f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)

CHROMA_DIR = "./chroma_db"


def build_pr_documents():
    """
    Turn each PR into a text 'document' summarizing its key facts.
    This is what gets embedded and searched over later.
    """
    query = """
        select
            f.repo,
            f.pr_number,
            f.title,
            f.was_merged,
            f.hours_to_merge,
            f.additions,
            f.deletions,
            f.changed_files,
            f.comments,
            c.login as author
        from fact_pull_requests f
        left join dim_contributor c on f.author_key = c.contributor_key
        where f.title is not null
    """
    df = pd.read_sql(query, engine)

    documents = []
    metadatas = []
    ids = []

    for _, row in df.iterrows():
        merge_status = (
            f"merged in {row['hours_to_merge']:.1f} hours"
            if row["was_merged"] and pd.notna(row["hours_to_merge"])
            else "not merged"
        )
        doc_text = (
            f"Pull request #{row['pr_number']} in {row['repo']} by {row['author']}: "
            f"\"{row['title']}\". Status: {merge_status}. "
            f"Changed {row['changed_files']} files "
            f"({row['additions']} additions, {row['deletions']} deletions). "
            f"Received {row['comments']} comments."
        )
        documents.append(doc_text)
        metadatas.append({"repo": row["repo"], "pr_number": int(row["pr_number"])})
        ids.append(f"{row['repo']}_{row['pr_number']}")

    return documents, metadatas, ids


def build_network_summary_documents():
    """
    Turn our network analysis findings into text documents too, so the RAG
    system can answer questions about contributor bottlenecks, not just PRs.
    """
    # These are the real findings from our network analysis - hardcoded here
    # since they're summary-level insights, not per-row warehouse data.
    summaries = [
        (
            "In the psf/requests repository, review work is moderately concentrated. "
            "The top reviewer, sigmavirus24, handles 27.2% of all reviews, followed by "
            "nateprewitt at 26.0% and Lukasa at 18.3%. Together the top 3 reviewers handle "
            "over 70% of all reviews in this repo."
        ),
        (
            "In the pallets/flask repository, review work shows high concentration risk. "
            "The top reviewer, davidism, handles 33.3% of all reviews and is also the most "
            "central connector in the collaboration network. This represents a bus factor risk: "
            "if davidism became unavailable, the review process would be significantly disrupted."
        ),
        (
            "In the tiangolo/fastapi repository, review work is healthily distributed. "
            "The top reviewer, YuriiMotov, handles only 7.5% of all reviews, spread across "
            "1,746 contributors. This is the healthiest review distribution "
            "of the three repos analyzed."
        ),
    ]

    documents = summaries
    metadatas = [
        {"repo": "psf/requests", "type": "network_summary"},
        {"repo": "pallets/flask", "type": "network_summary"},
        {"repo": "tiangolo/fastapi", "type": "network_summary"},
    ]
    ids = ["network_summary_requests", "network_summary_flask", "network_summary_fastapi"]

    return documents, metadatas, ids


def main():
    """Embed warehouse and network documents into the local Chroma collection."""
    print("Loading embedding model (this downloads ~90MB the first time)...")
    model = SentenceTransformer("all-MiniLM-L6-v2")

    print("Building documents from warehouse data...")
    pr_docs, pr_metas, pr_ids = build_pr_documents()
    network_docs, network_metas, network_ids = build_network_summary_documents()

    all_docs = pr_docs + network_docs
    all_metas = pr_metas + network_metas
    all_ids = pr_ids + network_ids

    print(f"Total documents to embed: {len(all_docs)}")

    print("Generating embeddings (this may take a few minutes for 12,000+ PRs)...")
    embeddings = model.encode(all_docs, show_progress_bar=True, batch_size=64)

    print("Storing in Chroma vector database...")
    client = chromadb.PersistentClient(path=CHROMA_DIR)
    collection = client.get_or_create_collection(name="pr_risk_knowledge")

    # Chroma has a max batch size, so we insert in chunks
    batch_size = 5000
    for i in range(0, len(all_docs), batch_size):
        collection.add(
            documents=all_docs[i : i + batch_size],
            embeddings=embeddings[i : i + batch_size].tolist(),
            metadatas=all_metas[i : i + batch_size],
            ids=all_ids[i : i + batch_size],
        )
        print(f"  Inserted batch {i} to {min(i+batch_size, len(all_docs))}")

    print(f"\nDone! Indexed {len(all_docs)} documents into Chroma at {CHROMA_DIR}")


if __name__ == "__main__":
    main()
