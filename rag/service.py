"""RAG 服务：检索 → 拼上下文 → 生成带引用的回答。

DeepSeek 只提供对话模型，没有 embedding 接口，所以语义能力只能靠"用对话模型帮忙"：
- query_expand ：先让模型把问题改写成几条检索式，再走 BM25，缓解"词面不同义"
- llm_rerank   ：先召回一批候选片段，让模型挑出最有用的几条，缓解"选错片段"

检索策略 mode：
- base / expand / coverage / section ：纯 BM25 及其上下文扩展（离线可跑）
- query_expand / llm_rerank         ：需要调用对话模型

拒答策略 refusal：
- inline    ：一个 prompt 里同时要求作答和拒答
- two_stage ：作答与"能不能答"的判断分开
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .index import BM25Index, tokenize
from .llm import LLM

REFUSE_TOKEN = "INSUFFICIENT_CONTEXT"

MODES = ("base", "expand", "coverage", "section", "query_expand", "llm_rerank")
REFUSALS = ("inline", "two_stage")

SYSTEM_PROMPT = """You are a documentation assistant for pytest.
Answer ONLY from the provided context. Do not use any outside knowledge.

Rules:
1. If the context does not contain the answer, reply exactly: INSUFFICIENT_CONTEXT
2. Otherwise answer concisely (<=120 words), in the same language as the question.
3. After the answer, list the source file names you used, one per line, prefixed with "SOURCES:".
"""

ANSWER_PROMPT = """You are a documentation assistant for pytest.
Answer the question using ONLY the provided context.

Rules:
1. Answer concisely (<=120 words), in the same language as the question.
2. If the context only partly covers it, answer what it does cover and note what is missing.
3. After the answer, list the source file names you used, one per line, prefixed with "SOURCES:".
"""

GATE_PROMPT = """You are a strict gatekeeper for a RAG system.
Decide whether the QUESTION can be answered using the CONTEXT.

Output ONLY compact JSON:
{"verdict": "answerable" | "not_answerable", "reason": "<15 words>"}

Rules:
- "answerable": the CONTEXT contains the facts needed, even if partial, so a correct answer is derivable.
- "not_answerable": the CONTEXT lacks the required facts, or answering would require outside knowledge.
"""

EXPAND_PROMPT = """Rewrite the question into 3 short English search queries.
Use vocabulary that would appear in pytest documentation (API names, option flags, terms).
Output ONLY the 3 queries, one per line, no numbering, no explanation."""

RERANK_PROMPT = """You are selecting context for a documentation QA system.

Given a QUESTION and numbered CANDIDATE passages, choose the 3 passages most likely to
contain the answer.

Output ONLY compact JSON: {"indices": [i, j, k]}

Rules:
- Choose exactly 3 indices from the list.
- Prefer passages that define the API, option or behavior asked about.
- If only one passage looks useful, still return 3 (least-bad first is not required)."""


def build_context(chunks: list[dict], max_chars: int = 1100) -> str:
    blocks = []
    for idx, chunk in enumerate(chunks, 1):
        text = chunk["text"][:max_chars]
        blocks.append(f"[{idx}] file={chunk['source']} section={chunk['section']}\n{text}")
    return "\n\n---\n\n".join(blocks)


def parse_sources(answer: str) -> list[str]:
    found = re.findall(r"SOURCES:(.*)", answer, re.S)
    if not found:
        return []
    names = re.findall(r"[a-z0-9_\-]+\.rst", found[-1].lower())
    return sorted(set(names))


def parse_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return {"verdict": "not_answerable", "reason": "gate output unparsable"}
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return {"verdict": "not_answerable", "reason": "gate json invalid"}
    verdict = str(data.get("verdict", "")).lower()
    if verdict not in ("answerable", "not_answerable"):
        verdict = "not_answerable"
    return {"verdict": verdict, "reason": str(data.get("reason", ""))[:120]}


class RAGService:
    def __init__(self, chunks_path: Path, k: int = 3, mode: str = "base",
                 refusal: str = "inline") -> None:
        if mode not in MODES:
            raise ValueError(f"mode 必须是 {MODES} 之一")
        if refusal not in REFUSALS:
            raise ValueError(f"refusal 必须是 {REFUSALS} 之一")
        self.chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
        self.index = BM25Index(self.chunks)
        self.k = k
        self.mode = mode
        self.refusal = refusal
        self.by_doc: dict[tuple[str, int], dict] = {
            (c["source"], c["doc_index"]): c for c in self.chunks
        }
        self.expanded_queries: list[str] = []

    # ---------------------------------------------------------- 候选排序

    def _doc_ranking(self, question: str) -> list[tuple[str, dict]]:
        pool = self.index.search(question, k=80)
        agg: dict[str, list[dict]] = {}
        for item in pool:
            agg.setdefault(item["source"], []).append(item)
        scored = []
        for source, items in agg.items():
            items.sort(key=lambda x: -x["score"])
            best = items[0]["score"]
            second = items[1]["score"] if len(items) > 1 else 0.0
            scored.append((best + 0.5 * second, source, items[0]))
        scored.sort(key=lambda x: -x[0])
        return [(source, best) for _, source, best in scored[: self.k]]

    def _coverage_ranking(self, question: str) -> list[tuple[str, dict]]:
        terms = set(tokenize(question))
        pool = self.index.search(question, k=80)
        scored = []
        for item in pool:
            text_terms = set(tokenize(item["text"] + " " + item["section"]))
            cover = len(terms & text_terms) / len(terms) if terms else 0.0
            scored.append((item["score"] * (1 + 0.8 * cover), item))
        scored.sort(key=lambda x: -x[0])
        seen: list[tuple[str, dict]] = []
        for _, item in scored:
            if any(item["source"] == src for src, _ in seen):
                continue
            seen.append((item["source"], item))
            if len(seen) >= self.k:
                break
        return seen

    def _expand_queries(self, question: str, llm: LLM) -> list[str]:
        raw = llm.chat(EXPAND_PROMPT, question, max_tokens=120)
        lines = [ln.strip(" -•\t") for ln in raw.splitlines() if ln.strip()]
        queries = [ln for ln in lines if len(ln) > 3][:3]
        self.expanded_queries = queries
        return queries

    def _query_expand_ranking(self, question: str, llm: LLM) -> list[tuple[str, dict]]:
        """原始问题 + 改写查询，分数按文档累加。"""
        queries = [question] + self._expand_queries(question, llm)
        agg: dict[str, list[dict]] = {}
        for q in queries:
            for item in self.index.search(q, k=40):
                agg.setdefault(item["source"], []).append(item)
        scored = []
        for source, items in agg.items():
            items.sort(key=lambda x: -x["score"])
            score = sum(i["score"] for i in items[:2])
            scored.append((score, source, items[0]))
        scored.sort(key=lambda x: -x[0])
        return [(source, best) for _, source, best in scored[: self.k]]

    def _llm_rerank(self, question: str, llm: LLM) -> list[dict]:
        """先 BM25 召回一批候选，再让模型挑 3 条。"""
        pool = self.index.search(question, k=12)
        if not pool:
            return []
        listing = []
        for idx, item in enumerate(pool, 1):
            snippet = item["text"][:260].replace("\n", " ")
            listing.append(f"[{idx}] {item['source']} / {item['section']}\n{snippet}")
        prompt = (
            f"# QUESTION\n{question}\n\n# CANDIDATES\n" + "\n\n".join(listing)
        )
        raw = llm.chat(RERANK_PROMPT, prompt, max_tokens=80)
        match = re.search(r"\{.*\}", raw, re.S)
        indices: list[int] = []
        if match:
            try:
                indices = [int(i) for i in json.loads(match.group(0)).get("indices", [])]
            except (json.JSONDecodeError, TypeError, ValueError):
                indices = []
        picked = [pool[i - 1] for i in indices if 1 <= i <= len(pool)]
        return picked[: self.k] if picked else pool[: self.k]

    def retrieve(self, question: str, llm: LLM | None = None) -> list[dict]:
        if self.mode == "llm_rerank":
            if llm is None:
                raise ValueError("llm_rerank 模式需要传入 llm")
            return self._llm_rerank(question, llm)

        if self.mode == "query_expand":
            if llm is None:
                raise ValueError("query_expand 模式需要传入 llm")
            picked = [chunk for _, chunk in self._query_expand_ranking(question, llm)]
        elif self.mode == "coverage":
            picked = [chunk for _, chunk in self._coverage_ranking(question)]
        else:
            picked = [chunk for _, chunk in self._doc_ranking(question)]

        if self.mode == "section":
            out: list[dict] = []
            budget = self.k * 2
            for chunk in picked:
                if len(out) >= budget:
                    break
                siblings = [c for c in self.chunks if c["section_id"] == chunk["section_id"]]
                siblings.sort(key=lambda c: c["doc_index"])
                for sib in siblings:
                    if len(out) >= budget:
                        break
                    if sib not in out:
                        out.append(sib)
            return out[:budget]

        if self.mode != "expand":
            return picked

        expanded: list[dict] = []
        budget = self.k * 2
        for chunk in picked:
            expanded.append(chunk)
            for offset in (-1, 1):
                if len(expanded) >= budget:
                    break
                neighbour = self.by_doc.get((chunk["source"], chunk["doc_index"] + offset))
                if neighbour and neighbour["section_id"] == chunk["section_id"]:
                    if neighbour not in expanded:
                        expanded.append(neighbour)
        return expanded[:budget]

    # ------------------------------------------------------------ 问答

    def answer(self, question: str, llm: LLM) -> dict:
        chunks = self.retrieve(question, llm)
        context = build_context(chunks)
        user = f"# Context\n{context}\n\n# Question\n{question}"

        if self.refusal == "two_stage":
            draft = llm.chat(ANSWER_PROMPT, user)
            gate = parse_json(
                llm.chat(GATE_PROMPT, f"# CONTEXT\n{context}\n\n# QUESTION\n{question}", max_tokens=150)
            )
            refused = gate["verdict"] == "not_answerable"
            body = REFUSE_TOKEN if refused else draft.split("SOURCES:")[0].strip()
            return {
                "question": question, "answer": body, "refused": refused,
                "cited": parse_sources(draft),
                "retrieved": [c["source"] for c in chunks],
                "context_chars": len(context), "context": context, "gate": gate,
            }

        raw = llm.chat(SYSTEM_PROMPT, user)
        return {
            "question": question,
            "answer": raw.split("SOURCES:")[0].strip(),
            "refused": REFUSE_TOKEN in raw,
            "cited": parse_sources(raw),
            "retrieved": [c["source"] for c in chunks],
            "context_chars": len(context), "context": context,
        }
