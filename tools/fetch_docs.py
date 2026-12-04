"""下载 pytest 官方文档（固定版本，保证可复现）。

文档不直接提交到仓库：一是体积，二是重分发他人文档要守规矩。
需要时现下，CI 里也一样。

用法：
    python tools/fetch_docs.py                # 默认 8.3.0
    python tools/fetch_docs.py --tag 8.2.2
"""
from __future__ import annotations

import argparse
import io
import sys
import tarfile
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DEFAULT_TAG = "8.3.0"


def fetch(tag: str) -> int:
    url = f"https://codeload.github.com/pytest-dev/pytest/tar.gz/refs/tags/{tag}"
    print(f"下载 pytest {tag} 源码包...")
    resp = httpx.get(url, timeout=300, follow_redirects=True)
    if resp.status_code != 200:
        print(f"下载失败：HTTP {resp.status_code}")
        return 1

    RAW.mkdir(parents=True, exist_ok=True)
    count = 0
    with tarfile.open(fileobj=io.BytesIO(resp.content)) as tar:
        for member in tar.getmembers():
            if "/doc/en/" not in member.name or not member.name.endswith(".rst"):
                continue
            if not member.isfile():
                continue
            target = RAW / Path(member.name).name
            with tar.extractfile(member) as handle:
                target.write_bytes(handle.read())
            count += 1
    print(f"解出 {count} 个 .rst 文件 -> {RAW.relative_to(ROOT)}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default=DEFAULT_TAG, help="pytest 版本号，固定版本才能复现")
    args = ap.parse_args()
    return fetch(args.tag)


if __name__ == "__main__":
    sys.exit(main())
