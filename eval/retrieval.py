"""检索层评测：先判断"文档有没有被召回来"，再谈生成。

指标口径：
- Hit@K    ：top-K 的**不同文档**里覆盖了全部期望文档，记 1
- MRR      ：第一个命中期望文档的倒数排名（按文档去重后的顺序）
- 多跳题要求期望文档**全部**命中，否则记 0（严格口径，宁可低估）
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent

import sys
sys.path.insert(0, str(ROOT))

from rag.index import BM25Index  # noqa: E402

CHUNKS = ROOT / "data" / "chunks.json"
EVALSET = ROOT / "evalset" / "questions.yaml"
ARTIFACTS = ROOT / "artifacts"


def docs_of(results: list[dict]) -> list[str]:
    """把 chunk 结果按文档去重，保留首次出现的顺序。"""
    seen: list[str] = []
    for item in results:
        if item["source"] not in seen:
            seen.append(item["source"])
    return seen


def docs_by_score(index: BM25Index, query: str, k: int, pool: int = 80) -> list[str]:
    """先把 chunk 分数按文档聚合（取该文档最高分 chunk + 次高分的一半），再排文档。

    动机：chunk 级排序会被"切得碎但命中多"的文档带偏；文档级聚合更接近
    "用户想要的是哪篇文档"这个真实目标。
    """
    results = index.search(query, k=pool)
    agg: dict[str, list[float]] = {}
    for item in results:
        agg.setdefault(item["source"], []).append(item["score"])
    ranked = []
    for source, scores in agg.items():
        scores.sort(reverse=True)
        best = scores[0]
        second = scores[1] if len(scores) > 1 else 0.0
        ranked.append((best + 0.5 * second, source))
    ranked.sort(key=lambda x: (-x[0], x[1]))
    return [source for _, source in ranked[:k]]


def evaluate(index: BM25Index, questions: list[dict], k: int, mode: str) -> list[dict]:
    rows = []
    for q in questions:
        if mode == "doc":
            ranked = docs_by_score(index, q["question"], k)
        else:
            ranked = docs_of(index.search(q["question"], k=k))[:k]
        expected = q.get("expected_sources") or []
        if not expected:
            rows.append({**q, "ranked": ranked, "hit": None, "rr": None, "coverage": None})
            continue
        covered = [src for src in expected if src in ranked]
        positions = [ranked.index(src) + 1 for src in covered]
        hit = len(covered) == len(expected)
        rr = (1.0 / min(positions)) if positions else 0.0
        rows.append({
            **q,
            "ranked": ranked,
            "hit": hit,
            "rr": rr,
            "coverage": len(covered) / len(expected),
        })
    return rows


def summarize(rows: list[dict], k: int) -> dict:
    scored = [r for r in rows if r["hit"] is not None]
    total = len(scored)
    hits = sum(1 for r in scored if r["hit"])
    mrr = sum(r["rr"] for r in scored) / total if total else 0.0
    coverage = sum(r["coverage"] for r in scored) / total if total else 0.0
    by_type: dict[str, dict] = {}
    for row in scored:
        stat = by_type.setdefault(row["type"], {"n": 0, "hit": 0, "cov": 0.0})
        stat["n"] += 1
        stat["hit"] += 1 if row["hit"] else 0
        stat["cov"] += row["coverage"]
    return {
        "k": k,
        "n_scored": total,
        "n_none": len(rows) - total,
        "hit_rate": hits / total if total else 0.0,
        "mrr": mrr,
        "coverage": coverage,
        "by_type": by_type,
    }


def render(rows: list[dict], summary: dict) -> str:
    lines = [
        "# RAG 检索层评测报告\n",
        f"- 评测集：{len(rows)} 题（可评分 {summary['n_scored']}，无答案 {summary['n_none']}）",
        f"- 检索方式：BM25，top-{summary['k']}",
        f"- **Hit@{summary['k']}**：{summary['hit_rate'] * 100:.1f}%",
        f"- **文档覆盖率**：{summary['coverage'] * 100:.1f}%（多跳题只算命中一部分也算部分分）",
        f"- **MRR**：{summary['mrr']:.3f}",
        "",
        "## 分类型\n",
        "| 类型 | 题数 | 命中 | 命中率 |",
        "|---|---|---|---|",
    ]
    for kind, stat in summary["by_type"].items():
        lines.append(
            f"| {kind} | {stat['n']} | {stat['hit']} | {stat['hit'] / stat['n'] * 100:.0f}% |"
        )

    lines += ["", "## 逐题\n", "| 题号 | 类型 | 问题 | 期望文档 | 命中 | 实际排名 |", "|---|---|---|---|---|---|"]
    for row in rows:
        if row["hit"] is None:
            continue
        mark = "✅" if row["hit"] else "❌"
        expect = ", ".join(row["expected_sources"])
        ranked = " > ".join(row["ranked"]) or "（无结果）"
        lines.append(f"| {row['id']} | {row['type']} | {row['question']} | {expect} | {mark} | {ranked} |")

    misses = [r for r in rows if r["hit"] is False]
    if misses:
        lines += ["", "## 失败分析\n"]
        for row in misses:
            lines.append(
                f"- **{row['id']}**（{row['question']}）：期望 {row['expected_sources']}，"
                f"实际 {row['ranked'] or '无召回'}"
            )
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="检索层评测")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--mode", default="chunk", choices=["chunk", "doc"],
                    help="chunk=按 chunk 排序去重；doc=按文档聚合分数排序")
    ap.add_argument("--report", default="retrieval_report.md")
    args = ap.parse_args()

    chunks = json.loads(CHUNKS.read_text(encoding="utf-8"))
    index = BM25Index(chunks)
    questions = yaml.safe_load(EVALSET.read_text(encoding="utf-8"))["questions"]

    rows = evaluate(index, questions, args.k, args.mode)
    summary = summarize(rows, args.k)
    summary["mode"] = args.mode

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    (ARTIFACTS / "retrieval_summary.json").write_text(
        json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    report = ARTIFACTS / args.report
    report.write_text(render(rows, summary), encoding="utf-8")

    print(f"Hit@{summary['k']} {summary['hit_rate'] * 100:.1f}%  MRR {summary['mrr']:.3f}")
    for kind, stat in summary["by_type"].items():
        print(f"  {kind:10} {stat['hit']}/{stat['n']}")
    misses = [r["id"] for r in rows if r["hit"] is False]
    if misses:
        print(f"  未命中：{', '.join(misses)}")
    print(f"报告：{report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
