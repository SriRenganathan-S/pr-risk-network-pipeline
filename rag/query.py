#!/usr/bin/env python3
import chromadb
import requests
from sentence_transformers import SentenceTransformer

CHROMA_DIR = "./chroma_db"
OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "llama3.2"


def retrieve_relevant_documents(question, model, collection, n_results=8):
    """
    Embed the question and find the most semantically similar documents.
    We always include the network analysis summaries alongside the top
    semantic matches, since they're rare (only 3 exist) and easily get
    outcompeted by the 12,000+ individual PR documents in pure similarity search.
    """
    question_embedding = model.encode([question]).tolist()
    results = collection.query(
        query_embeddings=question_embedding,
        n_results=n_results,
    )
    semantic_matches = results["documents"][0]

    # Always fetch the 3 network summaries directly by ID, so questions
    # about bottlenecks/risk/concentration always have this context available
    network_summaries = collection.get(
        ids=["network_summary_requests", "network_summary_flask", "network_summary_fastapi"]
    )["documents"]

    # Combine, avoiding duplicates
    combined = network_summaries + [doc for doc in semantic_matches if doc not in network_summaries]
    return combined


def generate_answer(question, context_documents):
    """Send the question + retrieved context to the local Ollama model."""
    context_text = "\n".join(f"- {doc}" for doc in context_documents)

    prompt = f"""You are a helpful assistant answering questions about GitHub repository
activity based on real data. Use ONLY the context below to answer. If the context
doesn't contain enough information to answer confidently, say so.

Context:
{context_text}

Question: {question}

Answer:"""

    response = requests.post(
        OLLAMA_URL,
        json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False},
        timeout=120,
    )
    response.raise_for_status()
    return response.json()["response"]


def answer_question(question, model, collection):
    """Retrieve context for question, generate an answer, and print it."""
    print(f"\nQuestion: {question}")
    print("Retrieving relevant context...")
    context_docs = retrieve_relevant_documents(question, model, collection)

    print(f"Found {len(context_docs)} relevant documents. Generating answer...\n")
    answer = generate_answer(question, context_docs)

    print("=" * 60)
    print("ANSWER:")
    print("=" * 60)
    print(answer)
    print()


def main():
    """Load the local RAG models and serve an interactive question loop."""
    print("Loading embedding model...")
    model = SentenceTransformer("all-MiniLM-L6-v2")

    print("Connecting to Chroma...")
    client = chromadb.PersistentClient(path=CHROMA_DIR)
    collection = client.get_or_create_collection(name="pr_risk_knowledge")

    print(f"\nReady! Collection has {collection.count()} documents indexed.")
    print("Type a question about the repos (or 'quit' to exit).\n")

    while True:
        question = input("Your question: ").strip()
        if question.lower() in ("quit", "exit"):
            break
        if not question:
            continue
        answer_question(question, model, collection)


if __name__ == "__main__":
    main()
