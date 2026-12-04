"""裁判自检：证明"判官"判得准，再谈它给出的分数。

指标（比总体准确率更重要）：
- 幻觉召回率：真正的 unsupported 里，判官抓到了多少 —— 漏判的代价是"编造被放过"
- 幻觉精确率：判官判 unsupported 的，有多少真的 unsupported —— 误判的代价是"好答案被冤枉"
- 混淆矩阵：看清错在哪一格
- 一致性：同一输入跑两次结论是否相同
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from judge.faithfulness import judge  # noqa: E402
from rag.llm import LLM  # noqa: E402

CASES = ROOT / "judge" / "cases.yaml"
ARTIFACTS = ROOT / "artifacts"
LABELS = ("supported", "unsupported", "refused")


def confusion(rows: list[dict]) -> dict:
    matrix = {exp: {got: 0 for got in LABELS} for exp in LABELS}
    for row in rows:
        matrix[row["expected"]][row["got"]] += 1
    return matrix


def rates(matrix: dict) -> dict:
    tp = matrix["unsupported"]["unsupported"]
    fn = sum(matrix["unsupported"][g] for g in LABELS if g != "unsupported")
    fp = sum(matrix[e]["unsupported"] for e in LABELS if e != "unsupported")
    recall = tp / (tp + fn) if tp + fn else 0.0
    precision = tp / (tp + fp) if tp + fp else 0.0
    return {"recall": recall, "precision": precision, "tp": tp, "fn": fn, "fp": fp}


def render(rows: list[dict], matrix: dict, stats: dict, checks: list[dict]) -> str:
    total = len(rows)
    correct = sum(1 for r in rows if r["got"] == r["expected"])
    lines = [
        "# 裁判（LLM-as-judge）自检报告\n",
        f"- 样本：{total} 条（正误由构造保证，非主观标注）",
        "- 模型：DeepSeek，temperature=0",
        "",
        "## 一、结论先行\n",
        f"- **总体准确率**：{correct}/{total}（{correct / total * 100:.1f}%）",
        f"- **幻觉召回率**：{stats['recall'] * 100:.0f}%（{stats['tp']} 抓到 / {stats['tp'] + stats['fn']} 实际）",
        f"- **幻觉精确率**：{stats['precision'] * 100:.0f}%（误判 {stats['fp']} 条）",
        "",
        "## 二、混淆矩阵\n",
        "| 期望 \\ 实际 | supported | unsupported | refused |",
        "|---|---|---|---|",
    ]
    for expected in LABELS:
        row = matrix[expected]
        lines.append(f"| {expected} | {row['supported']} | {row['unsupported']} | {row['refused']} |")

    lines += ["", "## 三、逐条\n", "| 用例 | 期望 | 实际 | 结果 | 理由 |", "|---|---|---|---|---|"]
    for row in rows:
        mark = "✅" if row["got"] == row["expected"] else "❌"
        lines.append(
            f"| {row['id']} | {row['expected']} | {row['got']} | {mark} | {row['reason'][:60]} |"
        )

    wrong = [r for r in rows if r["got"] != r["expected"]]
    if wrong:
        lines += ["", "## 四、错判分析\n"]
        for row in wrong:
            lines.append(f"- **{row['id']}**（期望 {row['expected']}，判成 {row['got']}）：{row['reason']}")

    lines += ["", "## 五、一致性\n", "| 用例 | 第一次 | 第二次 | 一致 |", "|---|---|---|---|"]
    for check in checks:
        lines.append(
            f"| {check['id']} | {check['first']} | {check['second']} | "
            f"{'✅' if check['first'] == check['second'] else '❌'} |"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="裁判自检")
    ap.add_argument("--repeat", type=int, default=3, help="一致性抽查的样本数")
    args = ap.parse_args()

    cases = yaml.safe_load(CASES.read_text(encoding="utf-8"))["cases"]
    llm = LLM()

    print(f"== 裁判自检：{len(cases)} 条 ==")
    rows = []
    for case in cases:
        verdict = judge(case["context"], case["answer"], llm)
        rows.append({
            "id": case["id"],
            "expected": case["expected"],
            "got": verdict["verdict"],
            "reason": verdict["reason"],
        })
        flag = "OK " if verdict["verdict"] == case["expected"] else "BAD"
        print(f"  {flag} {case['id']:3} 期望 {case['expected']:11} 实际 {verdict['verdict']}")

    checks = []
    for case in cases[: args.repeat]:
        first = judge(case["context"], case["answer"], llm)["verdict"]
        second = judge(case["context"], case["answer"], llm)["verdict"]
        checks.append({"id": case["id"], "first": first, "second": second})

    matrix = confusion(rows)
    stats = rates(matrix)

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    (ARTIFACTS / "judge_summary.json").write_text(
        json.dumps({"rows": rows, "matrix": matrix, "stats": stats,
                    "checks": checks, "usage": llm.usage()},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    report = ARTIFACTS / "judge_report.md"
    report.write_text(render(rows, matrix, stats, checks), encoding="utf-8")

    correct = sum(1 for r in rows if r["got"] == r["expected"])
    print(f"\n准确率 {correct}/{len(rows)}  幻觉召回 {stats['recall'] * 100:.0f}%  "
          f"精确 {stats['precision'] * 100:.0f}%  tokens {llm.usage()['total_tokens']}")
    print(f"报告：{report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
