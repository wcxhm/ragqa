"""BM25 检索（纯 Python，零依赖可跑）。

为什么不直接上向量检索：评测要先有"可复现的基线"。BM25 完全确定性，
同样的索引和查询永远给同样的排序，适合先建立指标、再讨论换向量检索带来的增益。
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

TOKEN = re.compile(r"[a-z0-9_]{2,}")


def tokenize(text: str) -> list[str]:
    return TOKEN.findall(text.lower())


class BM25Index:
    def __init__(self, chunks: list[dict], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks = chunks
        self.k1 = k1
        self.b = b
        self.docs = [tokenize(c["text"] + " " + c["section"]) for c in chunks]
        self.doc_len = [len(d) for d in self.docs]
        self.avgdl = sum(self.doc_len) / len(self.doc_len) if self.doc_len else 0.0
        self.tf = [Counter(d) for d in self.docs]
        df: Counter = Counter()
        for d in self.docs:
            for term in set(d):
                df[term] += 1
        n = len(self.docs)
        self.idf = {
            term: math.log(1 + (n - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

    def search(self, query: str, k: int = 5) -> list[dict]:
        terms = tokenize(query)
        scored: list[tuple[float, int]] = []
        for idx, tf in enumerate(self.tf):
            score = 0.0
            dl = self.doc_len[idx]
            for term in terms:
                freq = tf.get(term)
                if not freq:
                    continue
                idf = self.idf.get(term, 0.0)
                denom = freq + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1))
                score += idf * freq * (self.k1 + 1) / denom
            if score > 0:
                scored.append((score, idx))
        scored.sort(key=lambda x: (-x[0], x[1]))
        results = []
        for score, idx in scored[:k]:
            item = dict(self.chunks[idx])
            item["score"] = round(score, 4)
            results.append(item)
        return results

    @classmethod
    def load(cls, path: Path) -> "BM25Index":
        return cls(json.loads(path.read_text(encoding="utf-8")))
