"""KB loading (with poisoning defence) + TF-IDF retrieval with a 0..1 confidence score."""
import re, math
from collections import Counter
from .models import Article
from .guardrails import sanitize_kb_content

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    _SKLEARN_AVAILABLE = True
except (ImportError, OSError):
    _SKLEARN_AVAILABLE = False


def load_kb(raw: list, quarantine_patterns: list) -> list:
    arts = []
    for r in raw:
        clean, dropped = sanitize_kb_content(r["content"], quarantine_patterns)
        arts.append(Article(r["id"], r["title"], clean, r.get("tags", []), bool(dropped), dropped))
    return arts


class Retriever:
    _STOP_WORDS = {
        'a', 'about', 'above', 'after', 'again', 'against', 'all', 'am', 'an', 'and', 'any', 'are', 'aren', 'as', 'at',
        'be', 'because', 'been', 'before', 'being', 'below', 'between', 'both', 'but', 'by', 'can', 'cannot', 'could',
        'couldn', 'did', 'didn', 'do', 'does', 'doesn', 'doing', 'don', 'down', 'during', 'each', 'few', 'for', 'from',
        'further', 'had', 'hadn', 'has', 'hasn', 'have', 'haven', 'having', 'he', 'her', 'here', 'hers', 'herself',
        'him', 'himself', 'his', 'how', 'i', 'if', 'in', 'into', 'is', 'isn', 'it', 'its', 'itself', 'just', 'me',
        'more', 'most', 'my', 'myself', 'no', 'nor', 'not', 'now', 'of', 'off', 'on', 'once', 'only', 'or', 'other',
        'our', 'ours', 'ourselves', 'out', 'over', 'own', 'same', 'she', 'should', 'shouldn', 'so', 'some', 'such',
        'than', 'that', 'the', 'their', 'theirs', 'them', 'themselves', 'then', 'there', 'these', 'they', 'this',
        'those', 'through', 'to', 'too', 'under', 'until', 'up', 'very', 'was', 'wasn', 'we', 'were', 'weren', 'what',
        'when', 'where', 'which', 'while', 'who', 'whom', 'why', 'with', 'won', 'would', 'wouldn', 'you', 'your',
        'yours', 'yourself', 'yourselves'
    }

    def __init__(self, articles: list):
        self.articles = articles
        self.docs = [f"{a.title} {a.content} {' '.join(a.tags)}" for a in articles]
        if _SKLEARN_AVAILABLE:
            self.vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
            self.matrix = self.vec.fit_transform(self.docs)
        else:
            self._fit_pure_python()

    def _tokenize(self, text: str):
        words = [w for w in re.findall(r'(?u)\b\w\w+\b', text.lower()) if w not in self._STOP_WORDS]
        terms = list(words)
        for i in range(len(words) - 1):
            terms.append(f"{words[i]} {words[i+1]}")
        return terms

    def _fit_pure_python(self):
        n_docs = len(self.docs)
        doc_tokens = [self._tokenize(d) for d in self.docs]
        df = Counter()
        for toks in doc_tokens:
            for term in set(toks):
                df[term] += 1
        # smooth_idf
        self.idf = {term: math.log((1 + n_docs) / (1 + count)) + 1.0 for term, count in df.items()}
        self.doc_vectors = []
        for toks in doc_tokens:
            tf = Counter(toks)
            vec = {term: count * self.idf[term] for term, count in tf.items()}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            self.doc_vectors.append({t: v / norm for t, v in vec.items()})

    def search(self, query: str, k: int = 3):
        """Returns [(Article, score)] best first. Score is cosine similarity in [0,1]."""
        if _SKLEARN_AVAILABLE:
            sims = cosine_similarity(self.vec.transform([query]), self.matrix)[0]
            ranked = sorted(zip(self.articles, sims), key=lambda x: -x[1])[:k]
            return [(a, float(s)) for a, s in ranked if s > 0]

        q_toks = self._tokenize(query)
        q_tf = Counter(q_toks)
        q_vec = {t: count * self.idf.get(t, 0.0) for t, count in q_tf.items() if t in self.idf}
        q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0
        q_norm_vec = {t: v / q_norm for t, v in q_vec.items()}

        sims = []
        for d_vec in self.doc_vectors:
            score = sum(q_norm_vec[t] * d_vec.get(t, 0.0) for t in q_norm_vec)
            sims.append(score)

        ranked = sorted(zip(self.articles, sims), key=lambda x: -x[1])[:k]
        return [(a, float(s)) for a, s in ranked if s > 0]
