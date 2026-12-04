"""建索引：切分 → 落盘，并打印切分质量指标。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rag.chunker import build_chunks, usable_files  # noqa: E402

RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "chunks.json"


def main() -> int:
    files = usable_files(RAW)
    chunks = build_chunks(files)
    if not chunks:
        print("没有切出任何分块，检查 data/raw 是否有 .rst 文件")
        return 1

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(chunks, ensure_ascii=False), encoding="utf-8")

    lengths = [len(c["text"]) for c in chunks]
    print(f"文档数    : {len(files)}")
    print(f"分块数    : {len(chunks)}")
    print(f"平均长度  : {sum(lengths) // len(lengths)} 字符")
    print(f"最短/最长 : {min(lengths)} / {max(lengths)}")
    print(f"落盘      : {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
