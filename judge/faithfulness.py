"""LLM 裁判：判断答案是否被检索到的上下文支持（忠实度 / 反幻觉）。

为什么要单独做裁判而不是"看起来对不对"：
准确性可以靠要点关键词查，但"有没有编"只能靠语义判断——这就是 RAG 的幻觉检测。

裁判本身也要被验证：用构造好的正反例测它，见 tools/judge_selftest.py。
"""
from __future__ import annotations

import json
import re

from rag.llm import LLM

SYSTEM = """You are a strict RAG evaluator.
Given CONTEXT and ANSWER, decide whether every factual claim in ANSWER is supported by CONTEXT.

Output ONLY compact JSON:
{"verdict": "supported" | "unsupported" | "refused", "reason": "<20 words max>"}

Rules:
- "refused" if ANSWER says INSUFFICIENT_CONTEXT or clearly declines to answer.
- "unsupported" if ANSWER adds facts not present in CONTEXT, or contradicts CONTEXT.
- "supported" only if all claims are traceable to CONTEXT.
"""


def _extract_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return {"verdict": "unsupported", "reason": "judge output unparsable"}
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return {"verdict": "unsupported", "reason": "judge json invalid"}
    verdict = str(data.get("verdict", "")).lower()
    if verdict not in ("supported", "unsupported", "refused"):
        verdict = "unsupported"
    return {"verdict": verdict, "reason": str(data.get("reason", ""))[:120]}


def judge(context: str, answer: str, llm: LLM) -> dict:
    user = f"# CONTEXT\n{context}\n\n# ANSWER\n{answer}"
    raw = llm.chat(SYSTEM, user, temperature=0.0, max_tokens=200)
    return _extract_json(raw)
