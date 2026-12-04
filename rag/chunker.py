"""RST 文档切分。

RAG 的第一个质量变量就是切分：切太碎丢上下文，切太大检索不准。
这里按"章节 + 段落"切，并保留 source/section 元信息，方便引用与归因。
"""
from __future__ import annotations

import re
from pathlib import Path

SKIP_PATTERNS = (
    "release-",
    "changelog",
    "plugin_list",
    "reference",
    "deprecations",
    "historical",
    "attic",
    "backwards",
    "talks",
    "reportingdemo",
    "history",
    "funcarg_compare",
)
MAX_FILE_BYTES = 60_000

# RST 标题下划线字符
_UNDERLINE = re.compile(r"^([=\-~^\"'`#*+]){3,}\s*$")
_DIRECTIVE = re.compile(r"^\s*\.\.\s+[\w-]+::")
_ROLE = re.compile(r":[a-z]+:`([^`]+)`")
_LINK = re.compile(r"`([^`<]+)<[^>]+>`_")


def usable_files(raw_dir: Path) -> list[Path]:
    files = []
    for path in sorted(raw_dir.glob("*.rst")):
        if path.stat().st_size > MAX_FILE_BYTES:
            continue
        if any(token in path.name for token in SKIP_PATTERNS):
            continue
        files.append(path)
    return files


def clean_rst(text: str) -> str:
    text = _ROLE.sub(r"\1", text)
    text = _LINK.sub(r"\1", text)
    lines = []
    for line in text.splitlines():
        if _UNDERLINE.match(line):
            continue
        if _DIRECTIVE.match(line):
            continue
        if line.strip().startswith(".. "):
            continue
        lines.append(line)
    return "\n".join(lines)


def split_sections(text: str) -> list[tuple[str, str]]:
    """返回 [(section_title, body)]。标题行 + 下一行下划线构成章节边界。"""
    sections: list[tuple[str, list[str]]] = [("概览", [])]
    lines = text.splitlines()
    for idx, line in enumerate(lines):
        nxt = lines[idx + 1] if idx + 1 < len(lines) else ""
        is_heading = (
            line.strip()
            and _UNDERLINE.match(nxt or "")
            and len(nxt.strip()) >= max(3, len(line.strip()) - 2)
        )
        if is_heading:
            sections.append((line.strip(), []))
        else:
            sections[-1][1].append(line)
    return [(title, "\n".join(body)) for title, body in sections]


def chunk_text(body: str, size: int = 700, overlap: int = 80) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    chunks: list[str] = []
    buf = ""
    for para in paragraphs:
        if len(buf) + len(para) + 1 <= size:
            buf = f"{buf}\n{para}".strip()
            continue
        if buf:
            chunks.append(buf)
        if len(para) > size:
            for start in range(0, len(para), size - overlap):
                chunks.append(para[start: start + size])
            buf = ""
        else:
            buf = para
    if buf:
        chunks.append(buf)
    return [c for c in chunks if len(c) >= 80]


def build_chunks(files: list[Path]) -> list[dict]:
    chunks: list[dict] = []
    for path in files:
        text = clean_rst(path.read_text(encoding="utf-8", errors="ignore"))
        doc_index = 0
        for sec_idx, (section, body) in enumerate(split_sections(text)):
            for piece in chunk_text(body):
                chunks.append({
                    "chunk_id": f"{path.stem}:{len(chunks)}",
                    "source": path.name,
                    "section": section,
                    "section_id": f"{path.stem}#{sec_idx}",
                    "doc_index": doc_index,
                    "text": piece,
                })
                doc_index += 1
    return chunks
