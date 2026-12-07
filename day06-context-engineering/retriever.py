"""Knowledge retrieval (the R in RAG).

Splits the markdown files in knowledge/ into sections and ranks them with
BM25, a classic keyword-based ranking. No embeddings or vector database
needed, which keeps the example small and fully local.
"""
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

STOPWORDS = set(
    "a an and are as at be by can do does for from how i in is it me my of on or "
    "our the there this to was we what when where which will with you your".split()
)


def tokenize(text):
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS]


@dataclass
class Chunk:
    source: str   # file name
    title: str    # "Bali, Indonesia > Best time to visit and weather"
    text: str


def load_chunks(folder):
    chunks = []
    for path in sorted(Path(folder).glob("*.md")):
        doc_title, section, lines = path.stem, None, []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("# "):
                doc_title = line[2:].strip()
            elif line.startswith("## "):
                if section and lines:
                    chunks.append(Chunk(path.name, f"{doc_title} > {section}", "\n".join(lines).strip()))
                section, lines = line[3:].strip(), []
            elif section:
                lines.append(line)
        if section and lines:
            chunks.append(Chunk(path.name, f"{doc_title} > {section}", "\n".join(lines).strip()))
    return chunks


class Retriever:
    def __init__(self, folder, k1=1.5, b=0.75):
        self.chunks = load_chunks(folder)
        # the section title is part of what we search, it's often the best signal
        self.docs = [tokenize(c.title + " " + c.text) for c in self.chunks]
        self.k1, self.b = k1, b
        self.avg_len = sum(len(d) for d in self.docs) / len(self.docs)
        df = Counter(word for doc in self.docs for word in set(doc))
        n = len(self.docs)
        self.idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in df.items()}

    def score(self, query_words, doc):
        counts = Counter(doc)
        score = 0.0
        for word in query_words:
            if word not in counts:
                continue
            tf = counts[word]
            norm = tf + self.k1 * (1 - self.b + self.b * len(doc) / self.avg_len)
            score += self.idf[word] * tf * (self.k1 + 1) / norm
        return score

    def search(self, query, top_k=3, min_score=1.0):
        words = tokenize(query)
        scored = [(self.score(words, doc), chunk) for doc, chunk in zip(self.docs, self.chunks)]
        scored = [(s, c) for s, c in scored if s >= min_score]
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return scored[:top_k]
