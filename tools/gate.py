"""CI 门禁：读评测结果，不达标就退出非零。

阈值有意设得保守——LLM 评测有随机性，门禁卡太紧会天天误报，
反而让人不信任 CI。这里只卡"明显退化"。

用法：
    python tools/gate.py --retrieval        # 卡检索层（不需要 API key）
    python tools/gate.py --end2end          # 卡端到端（需要 API key）
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS = ROOT / "artifacts"

# 实测值：检索 Hit@5 = 86.7%，端到端 base 11-12/18。留出波动空间。
MIN_HIT_RATE = 0.80
MIN_PASS = 10


def check_retrieval() -> bool:
    path = ARTIFACTS / "retrieval_summary.json"
    if not path.exists():
        print(f"缺少 {path}，先跑 eval/retrieval.py")
        return False
    data = json.loads(path.read_text(encoding="utf-8"))
    summary = data["summary"]
    hit = summary["hit_rate"]
    print(f"检索层：Hit@{summary['k']} = {hit * 100:.1f}%（门禁 ≥ {MIN_HIT_RATE * 100:.0f}%）")
    misses = [r["id"] for r in data["rows"] if r.get("hit") is False]
    if misses:
        print(f"  未命中：{', '.join(misses)}")
    return hit >= MIN_HIT_RATE


def check_end2end() -> bool:
    path = ARTIFACTS / "generate_rows.json"
    if not path.exists():
        print(f"缺少 {path}，先跑 eval/generate.py")
        return False
    rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
    passed = sum(1 for r in rows if r["passed"])
    total = len(rows)
    print(f"端到端：{passed}/{total} 通过（门禁 ≥ {MIN_PASS}/{total}）")
    if passed < MIN_PASS:
        for row in rows:
            if not row["passed"]:
                print(f"  失败 {row['id']}（{row['type']}）拒答={row['refused']} 覆盖={row['coverage']:.0%}")
    return passed >= MIN_PASS


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--retrieval", action="store_true")
    ap.add_argument("--end2end", action="store_true")
    args = ap.parse_args()
    if not (args.retrieval or args.end2end):
        ap.error("至少指定 --retrieval 或 --end2end")

    ok = True
    if args.retrieval:
        ok &= check_retrieval()
    if args.end2end:
        ok &= check_end2end()
    print("门禁通过" if ok else "门禁未通过")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
