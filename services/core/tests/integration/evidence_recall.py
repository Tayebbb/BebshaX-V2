"""Compare the two production Evidence Search rankings on a fixed set of labels."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from statistics import mean

from bebshax.domain.sources.embedding import EMBEDDING_SPACE
from bebshax.domain.sources.search import PostgresEvidenceSearch
from bebshax.llm import Budget, Mode, RunContext

_DIRECTORY = Path(__file__).resolve().parents[4] / "evals" / "be06"
_K = 8


def load_dataset():
    corpus_bytes = (_DIRECTORY / "corpus.jsonl").read_bytes()
    query_bytes = (_DIRECTORY / "queries.jsonl").read_bytes()
    corpus = [json.loads(line) for line in corpus_bytes.splitlines()]
    queries = [json.loads(line) for line in query_bytes.splitlines()]
    chunk_labels = {doc["id"] for doc in corpus}
    if len(chunk_labels) != len(corpus) or len(corpus) <= _K:
        raise ValueError("The corpus must contain more than eight unique Source Chunks.")
    if (len(queries) != 20 or len({row["id"] for row in queries}) != 20
            or sorted(row["language"] for row in queries) != ["bn"] * 10 + ["en"] * 10):
        raise ValueError("Expected 20 labeled queries, split evenly between English and Bangla.")
    for row in queries:
        relevant = row["relevant"]
        if (not row["query"].strip() or not relevant or len(set(relevant)) != len(relevant)
                or not set(relevant) <= chunk_labels):
            raise ValueError(f"Invalid query or Source Chunk labels for {row['id']}.")
    return corpus, queries, hashlib.sha256(corpus_bytes + b"\0" + query_bytes).hexdigest()


async def evaluate(sessions, scope, embeddings, labels_by_chunk, *, verification):
    """A verified LIVE run requires an independently recorded verification reference."""
    corpus, queries, fingerprint = load_dataset()
    if len(labels_by_chunk) != len(corpus) or set(labels_by_chunk.values()) != {doc["id"] for doc in corpus}:
        raise ValueError("The persisted Source Chunks must match the corpus labels one to one.")
    paths = []
    context = RunContext(scope.run_id, Mode.LIVE, Budget(max_calls=60, max_tokens=100_000))
    runs = {
        "full_text": PostgresEvidenceSearch(sessions, on_ranking=paths.append),
        "hybrid": PostgresEvidenceSearch(sessions, embeddings=embeddings, run_context=context, on_ranking=paths.append),
    }
    rows = []
    for query in queries:
        row = {"id": query["id"], "language": query["language"], "relevant": query["relevant"]}
        for ranking, search in runs.items():
            paths.clear()
            result = await search({"query": query["query"], "k": _K}, scope)
            if paths != [ranking]:
                raise RuntimeError(f"{query['id']}: requested {ranking}, observed {paths}.")
            chunks = [labels_by_chunk[hit["chunk_id"]] for hit in result["hits"]]
            if len(chunks) > _K or len(set(chunks)) != len(chunks):
                raise RuntimeError(f"{query['id']}: invalid {ranking} results.")
            row[ranking] = {
                "ranking": ranking,
                "hits": chunks,
                "recall_at_8": len(set(chunks).intersection(query["relevant"])) / len(query["relevant"]),
            }
        rows.append(row)
    scores = {ranking: mean(row[ranking]["recall_at_8"] for row in rows) for ranking in runs}
    difference = round(scores["hybrid"] - scores["full_text"], 12)
    return {
        "eligibility": "verified_live" if verification else "controlled",
        "embedding_space": EMBEDDING_SPACE,
        "verification_reference": verification,
        "dataset_sha256": fingerprint,
        "k": _K,
        "mean_recall_at_8": scores,
        "hybrid_minus_full_text": difference,
        "meets_quality_gate": difference > 0 if verification else None,
        "queries": rows,
    }
