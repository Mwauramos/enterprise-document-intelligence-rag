"""BM25, latent semantic vectors and reciprocal-rank fusion."""
from collections import Counter
import re

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import CountVectorizer, TfidfTransformer
from sklearn.preprocessing import normalize
from threadpoolctl import threadpool_limits

from .types import Hit

SEARCH_VERSION = "bm25-lsa96-rrf-v1"
STOP = {"a", "an", "what", "in", "with", "of", "the", "for", "and", "on", "is", "was", "were", "are", "how", "did", "to", "i", "using", "from", "reported", "shown", "county", "counties", "fact", "sheet", "figure", "values"}
TOKEN = re.compile(r"[a-z0-9]+")


def terms(text):
    return [word for word in TOKEN.findall(text.lower()) if word not in STOP]


class SearchIndex:
    def __init__(self, chunks):
        self.chunks = chunks
        self.vectorizer = CountVectorizer(analyzer=terms, dtype=np.float64)
        self.transformer = TfidfTransformer()
        self.encoder = None
        if not chunks:
            return
        texts = [f"{chunk.title} {chunk.section} {chunk.text}" for chunk in chunks]
        if not any(terms(chunk) for chunk in texts):
            self.chunks = []
            return
        matrix = self.vectorizer.fit_transform(texts)
        n, features = matrix.shape
        self.lengths = np.asarray(matrix.sum(axis=1)).ravel()
        self.avg_length = self.lengths.mean()
        self.postings = matrix.tocsc()
        counts = np.diff(self.postings.indptr)
        self.idf = np.log1p((n - counts + 0.5) / (counts + 0.5))
        self.tfidf = self.transformer.fit_transform(matrix)
        dimensions = min(96, n - 1, features - 1)
        if dimensions >= 2:
            self.encoder = TruncatedSVD(n_components=dimensions, random_state=42, n_iter=5)
            with threadpool_limits(limits=2):
                self.dense = normalize(self.encoder.fit_transform(self.tfidf))

    def bm25(self, counts):
        scores = np.zeros(len(self.chunks))
        for term in counts.indices:
            lower, upper = self.postings.indptr[term:term+2]
            rows = self.postings.indices[lower:upper]
            tf = self.postings.data[lower:upper]
            length_penalty = 1.5 * (0.25 + 0.75 * self.lengths[rows] / self.avg_length)
            scores[rows] += self.idf[term] * 2.5 * tf / (tf + length_penalty)
        return scores

    def semantic(self, counts):
        query = self.transformer.transform(counts)
        if self.encoder is None:
            return (self.tfidf @ query.T).toarray().ravel()
        with threadpool_limits(limits=2, user_api="blas"):
            projection = normalize(self.encoder.transform(query))[0]
            return np.einsum("ij,j->i", self.dense, projection)

    def search(self, query, mode="hybrid", k=5, documents=(), year=None, kind=None, rerank=False, scorer=None):
        if not self.chunks:
            return []
        if mode not in {"lexical", "dense", "hybrid"} or not 1 <= k <= 50:
            raise ValueError("Invalid search configuration")
        counts = self.vectorizer.transform([query])
        if not counts.nnz:
            return []
        allowed = np.array([i for i, chunk in enumerate(self.chunks)
                            if (not documents or chunk.document in documents)
                            and (year is None or chunk.year == year)
                            and (kind is None or chunk.kind == kind)], dtype=int)

        def rank(values):
            indices = allowed[np.argsort(-values[allowed], kind="stable")[:max(k, 60)]]
            return [(int(i), float(values[i])) for i in indices if values[i] > 1e-8]

        if mode == "lexical":
            ranked = rank(self.bm25(counts))
        elif mode == "dense":
            ranked = rank(self.semantic(counts))
        else:
            merged = Counter()
            for values in (self.bm25(counts), self.semantic(counts)):
                for position, (i, _) in enumerate(rank(values), 1):
                    merged[i] += 1 / (40 + position)
            ranked = sorted(merged.items(), key=lambda pair: (-pair[1], pair[0]))

        if rerank and ranked:
            ranked = ranked[:max(k, 24)]
            if scorer is not None:
                scores = scorer(query, [self.chunks[i].text for i, _ in ranked])
                ranked = sorted(zip([i for i, _ in ranked], map(float, scores)), key=lambda p: -p[1])
            else:
                query_terms = set(terms(query))
                ranked = sorted(ranked, key=lambda pair: -self.coverage(self.chunks[pair[0]], query_terms))
        return [Hit(self.chunks[i], score) for i, score in ranked[:k]]

    def coverage(self, chunk, query_terms):
        words = set(terms(chunk.title + " " + chunk.section + " " + chunk.text))
        return sum(self.idf[i] for word in (words & query_terms) if (i := self.vectorizer.vocabulary_.get(word)) is not None)


def local_cross_encoder(path):
    """Load a compatible pre-downloaded sentence-transformers model, if installed."""
    from pathlib import Path
    from sentence_transformers import CrossEncoder
    if not Path(path).is_dir():
        raise ValueError("Cross-encoder needs a local model directory")
    model = CrossEncoder(path, local_files_only=True, trust_remote_code=False, max_length=384)
    return lambda query, passages: model.predict([(query, passage) for passage in passages])
