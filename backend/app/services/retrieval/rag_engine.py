import io
import uuid
from typing import Any, Dict, List, Optional
import numpy as np
from pypdf import PdfReader
from docx import Document as DocxDocument
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


class HybridRAGEngine:
    """Hybrid lexical RAG engine combining BM25 + TF-IDF Cosine Retrieval with Reciprocal Rank Fusion (RRF)."""

    def __init__(self) -> None:
        self.chunks: List[Dict[str, Any]] = []
        self._bm25: Optional[BM25Okapi] = None
        self._vectorizer = TfidfVectorizer(stop_words="english")
        self._tfidf_matrix = None

    def extract_text(self, filename: str, content_bytes: bytes) -> str:
        lower = filename.lower()
        if lower.endswith(".pdf"):
            reader = PdfReader(io.BytesIO(content_bytes))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        elif lower.endswith(".docx"):
            doc = DocxDocument(io.BytesIO(content_bytes))
            return "\n".join(p.text for p in doc.paragraphs)
        else:
            return content_bytes.decode("utf-8", errors="replace")

    def chunk_text(self, text: str, chunk_size: int = 400, overlap: int = 60) -> List[str]:
        words = text.split()
        if not words:
            return []
        chunks = []
        i = 0
        while i < len(words):
            chunk = " ".join(words[i : i + chunk_size])
            chunks.append(chunk)
            i += max(1, chunk_size - overlap)
        return chunks

    def index_document(self, document_id: str, filename: str, text: str) -> List[Dict[str, Any]]:
        raw_chunks = self.chunk_text(text)
        added = []
        for idx, c in enumerate(raw_chunks):
            chunk_obj = {
                "id": f"{document_id}_c{idx}_{uuid.uuid4().hex[:6]}",
                "document_id": document_id,
                "filename": filename,
                "chunk_index": idx,
                "content": c,
            }
            self.chunks.append(chunk_obj)
            added.append(chunk_obj)
        self._rebuild_indices()
        return added

    def remove_document(self, document_id: str) -> None:
        self.chunks = [c for c in self.chunks if c["document_id"] != document_id]
        self._rebuild_indices()

    def load_chunks(self, chunk_records: List[Dict[str, Any]]) -> None:
        """Hydrate in-memory retrieval indices from persisted document chunks."""
        self.chunks = [
            {
                "id": c.get("id") or c.get("chunk_id") or f"{c['document_id']}_c{c.get('chunk_index', 0)}",
                "document_id": c["document_id"],
                "filename": c.get("filename", "document"),
                "chunk_index": c.get("chunk_index", 0),
                "content": c.get("content", ""),
            }
            for c in chunk_records
            if c.get("document_id") and c.get("content")
        ]
        self._rebuild_indices()

    def _rebuild_indices(self) -> None:
        if not self.chunks:
            self._bm25 = None
            self._tfidf_matrix = None
            return
        tokenized = [c["content"].lower().split() for c in self.chunks]
        self._bm25 = BM25Okapi(tokenized)
        self._tfidf_matrix = self._vectorizer.fit_transform([c["content"] for c in self.chunks])

    def retrieve(
        self,
        query: str,
        top_k: int = 4,
        document_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        if not self.chunks or self._bm25 is None or self._tfidf_matrix is None:
            return []

        q_tokens = query.lower().split()
        bm25_scores = self._bm25.get_scores(q_tokens)
        q_vec = self._vectorizer.transform([query])
        dense_scores = cosine_similarity(q_vec, self._tfidf_matrix).flatten()

        # Reciprocal Rank Fusion (RRF)
        bm25_ranks = np.argsort(-bm25_scores)
        dense_ranks = np.argsort(-dense_scores)
        rrf_scores = np.zeros(len(self.chunks))
        k = 60.0
        for rank, idx in enumerate(bm25_ranks):
            rrf_scores[idx] += 1.0 / (k + rank + 1)
        for rank, idx in enumerate(dense_ranks):
            rrf_scores[idx] += 2.0 / (k + rank + 1)

        ranked_indices = np.argsort(-rrf_scores)
        results = []
        for rank_pos, idx in enumerate(ranked_indices):
            chunk = self.chunks[int(idx)]
            if document_ids and chunk["document_id"] not in document_ids:
                continue
            bm25_s = round(float(bm25_scores[int(idx)]), 4)
            dense_s = round(float(dense_scores[int(idx)]), 4)
            hyb_s = round(float(rrf_scores[int(idx)]), 4)
            results.append(
                {
                    **chunk,
                    "bm25_score": bm25_s,
                    "dense_score": dense_s,
                    "hybrid_score": hyb_s,
                    "rank": len(results) + 1,
                    "included": True,
                    "reason": f"Selected in top-{top_k} RRF fusion (BM25={bm25_s}, TF-IDF Cosine={dense_s}).",
                }
            )
            if len(results) >= top_k:
                break
        return results

    def evaluate_retrieval(self, eval_cases: List[Dict[str, Any]], k: int = 3) -> Dict[str, Any]:
        """Computes Recall@K and Mean Reciprocal Rank (MRR) on a labelled evaluation dataset."""
        if not eval_cases:
            return {"recall_at_k": 0.0, "mrr": 0.0, "k": k, "evaluated_cases": 0, "details": []}
        recalls = []
        rrs = []
        details = []
        for case in eval_cases:
            q = case["query"]
            expected_doc_id = case["expected_document_id"]
            hits = self.retrieve(q, top_k=k)
            hit_doc_ids = [h["document_id"] for h in hits]
            found_rank = next((i + 1 for i, d in enumerate(hit_doc_ids) if d == expected_doc_id), None)
            recall = 1.0 if found_rank is not None else 0.0
            rr = (1.0 / found_rank) if found_rank is not None else 0.0
            recalls.append(recall)
            rrs.append(rr)
            details.append({
                "query": q,
                "expected_document_id": expected_doc_id,
                "retrieved_document_ids": hit_doc_ids,
                "found_at_rank": found_rank,
                "recall": recall,
                "reciprocal_rank": round(rr, 4),
            })
        return {
            "k": k,
            "evaluated_cases": len(eval_cases),
            "recall_at_k": round(sum(recalls) / len(recalls), 4),
            "mrr": round(sum(rrs) / len(rrs), 4),
            "details": details,
        }
