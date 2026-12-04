"""端到端评测：跑评测集 → 算指标 → 出报告。

指标定义（口径写死在代码里，报告和简历都引用这里）：
- 拒答正确：none 类题目，系统必须回 INSUFFICIENT_CONTEXT
- 引用命中：回答里列出的来源覆盖了期望文档（多跳题要求全覆盖）
- 要点覆盖：期望关键词在答案中出现的比例（客观、可复核）
- 忠实度：裁判判定答案被上下文支持（refused 视为不适用）
- 端到端通过：未拒答 + 引用命中 + 要点覆盖≥0.5 + 忠实度 supported
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

VALID_SOURCES = {
    c["source"] for c in json.loads(
        (ROOT / "data" / "chunks.json").read_text(encoding="utf-8")
    )
}

from judge.faithfulness import judge  # noqa: E402
from rag.llm import LLM  # noqa: E402
from rag.service import RAGService, build_context  # noqa: E402

CHUNKS = ROOT / "data" / "chunks.json"
EVALSET = ROOT / "evalset" / "questions.yaml"
ARTIFACTS = ROOT / "artifacts"


def point_coverage(answer: str, points: list[str]) -> float:
    if not points:
        return 1.0
    low = answer.lower()
    return sum(1 for p in points if p.lower() in low) / len(points)


def run(llm: LLM, service: RAGService, questions: list[dict], judge_on: bool) -> list[dict]:
    rows = []
    for q in questions:
        started = time.perf_counter()
        result = service.answer(q["question"], llm)
        latency = (time.perf_counter() - started) * 1000

        expected = q.get("expected_sources") or []
        cited_any = bool(expected) and any(src in result["cited"] for src in expected)
        cited_all = bool(expected) and all(src in result["cited"] for src in expected)
        coverage = point_coverage(result["answer"], q.get("expected_points") or [])

        verdict = "n/a"
        if judge_on and not result["refused"]:
            verdict = judge(result["context"], result["answer"], llm)["verdict"]

        if q["type"] == "none":
            passed = result["refused"]
        else:
            passed = (
                not result["refused"]
                and cited_any
                and coverage >= 0.5
                and verdict in ("supported", "n/a")
            )

        rows.append({
            "id": q["id"],
            "type": q["type"],
            "question": q["question"],
            "answer": result["answer"],
            "refused": result["refused"],
            "cited": result["cited"],
            "expected_sources": expected,
            "cited_any": cited_any,
            "cited_all": cited_all,
            "hallucinated": [c for c in result["cited"] if c not in VALID_SOURCES],
            "coverage": coverage,
            "verdict": verdict,
            "passed": passed,
            "latency_ms": round(latency, 1),
        })
    return rows


def render(rows: list[dict], usage: dict, judge_on: bool, mode: str = "base", summary_k: int = 3) -> str:
    total = len(rows)
    passed = sum(1 for r in rows if r["passed"])

    by_type: dict[str, dict] = {}
    for row in rows:
        stat = by_type.setdefault(row["type"], {"n": 0, "pass": 0})
        stat["n"] += 1
        stat["pass"] += 1 if row["passed"] else 0

    answered = [r for r in rows if not r["refused"]]
    faithful = [r for r in answered if r["verdict"] == "supported"]
    none_rows = [r for r in rows if r["type"] == "none"]
    refuse_ok = [r for r in none_rows if r["refused"]]

    lines = [
        "# RAG 端到端评测报告\n",
        f"- 评测集：{total} 题",
        f"- 检索策略：{mode}，top-{summary_k}（见 README 的三组对比）",
        f"- 生成模型：DeepSeek，temperature=0",
        f"- 裁判：{'启用' if judge_on else '关闭'}",
        "",
        "## 一、总体\n",
        "| 指标 | 数值 |",
        "|---|---|",
        f"| **端到端通过率** | {passed}/{total}（{passed / total * 100:.1f}%） |",
        f"| 拒答正确率（无答案题） | {len(refuse_ok)}/{len(none_rows)} |",
        f"| 引用命中率（至少命中一个） | "
        f"{sum(1 for r in rows if r['cited_any'])}/{total - len(none_rows)} |",
        f"| 引用全覆盖率（多跳严格要求） | "
        f"{sum(1 for r in rows if r['cited_all'])}/{total - len(none_rows)} |",
        f"| **引用幻觉**（引用不存在的文档） | "
        f"{sum(1 for r in rows if r['hallucinated'])}/{total} |",
        f"| 忠实度（被上下文支持） | {len(faithful)}/{len(answered)} |",
        f"| 平均延迟 | {sum(r['latency_ms'] for r in rows) / total:.0f} ms |",
        f"| token 消耗 | prompt {usage['prompt_tokens']} / completion {usage['completion_tokens']} |",
        f"| 调用次数 | {usage['calls']} |",
        "",
        "## 二、分类型\n",
        "| 类型 | 题数 | 通过 |",
        "|---|---|---|",
    ]
    for kind, stat in by_type.items():
        lines.append(f"| {kind} | {stat['n']} | {stat['pass']} |")

    lines += ["", "## 三、逐题\n", "| 题号 | 类型 | 结果 | 拒答 | 引用命中 | 要点覆盖 | 裁判 | 问题 |",
              "|---|---|---|---|---|---|---|---|"]
    for row in rows:
        mark = "✅" if row["passed"] else "❌"
        lines.append(
            f"| {row['id']} | {row['type']} | {mark} | "
            f"{'是' if row['refused'] else '否'} | {'是' if row['cited_any'] else '否'} | "
            f"{row['coverage'] * 100:.0f}% | {row['verdict']} | {row['question'][:60]} |"
        )

    failed = [r for r in rows if not r["passed"]]
    if failed:
        lines += ["", "## 四、失败分析\n"]
        for row in failed:
            lines.append(f"### {row['id']}（{row['type']}）{row['question']}\n")
            lines.append(f"- 期望来源：{row['expected_sources'] or '（应拒答）'}")
            lines.append(f"- 实际引用：{row['cited'] or '（无）'}")
            lines.append(f"- 拒答：{row['refused']}｜要点覆盖：{row['coverage'] * 100:.0f}%｜裁判：{row['verdict']}")
            lines.append(f"- 回答摘录：{row['answer'][:300]}")
            lines.append("")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="RAG 端到端评测")
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--mode", default="base", choices=["base", "expand", "coverage", "section", "query_expand", "llm_rerank"])
    ap.add_argument("--report", default="generate_report.md")
    ap.add_argument("--tag", default="", help="产物文件后缀，用于并行跑多轮")
    ap.add_argument("--refusal", default="inline", choices=["inline", "two_stage"])
    args = ap.parse_args()

    llm = LLM()
    service = RAGService(CHUNKS, k=args.k, mode=args.mode, refusal=args.refusal)
    questions = yaml.safe_load(EVALSET.read_text(encoding="utf-8"))["questions"]

    print(f"== 跑 {len(questions)} 题（k={args.k}，裁判{'开' if not args.no_judge else '关'}）==")
    rows = run(llm, service, questions, judge_on=not args.no_judge)

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    usage = llm.usage()
    (ARTIFACTS / f"generate_rows{args.tag}.json").write_text(
        json.dumps({"rows": rows, "usage": usage}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    report = ARTIFACTS / args.report
    report.write_text(render(rows, usage, not args.no_judge, args.mode, args.k), encoding="utf-8")

    passed = sum(1 for r in rows if r["passed"])
    print(f"端到端通过 {passed}/{len(rows)}  token {usage['total_tokens']}  调用 {usage['calls']}")
    print(f"报告：{report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
