#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIS Flow Harness — PDF → 원문 보존형 마크다운 변환기 (ingest용).

markitdown은 쪽 표시를 넣지 않고 표를 줄 단위로 풀어 버린다. 이 스크립트는 pdfplumber로
  - 쪽마다 `<!-- p.N -->` 쪽 표시를 넣고
  - 표를 마크다운 표로 옮기고 (칸 안 줄바꿈은 <br>)
  - 두 쪽 이상에서 되풀이되는 머리말·꼬리말과 쪽 번호만 있는 줄을 걷어낸다.
결과는 바로 파일로 쓴다. 표준 출력에는 건수 요약만 낸다(원문을 대화에 싣지 않기 위해서다).

사용법
    python pdf_to_md.py <원본.pdf> -o <출력.md> [--force] [--keep-repeated]

지키는 규칙 (ingest 2절 경량화 규칙)
  - 머리말·꼬리말은 쪽 위·아래 가장자리에서 같은 문구가 두 쪽 이상 되풀이될 때만 걷어낸다.
  - 배포 제한·대외비·저작권 문구는 되풀이되더라도 처음 한 번은 남기고, 요약에 알린다.
  - 글자가 없는 쪽은 쪽 표시만 남긴다. 모든 쪽에 글자가 없으면 스캔 PDF로 보고 파일을 만들지 않는다.
  - 내용을 요약하거나 고쳐 쓰지 않는다. 그림 속 글자는 읽지 않는다(OCR 없음).

종료 코드: 0 성공 / 1 글자가 없는 PDF(스캔본, OCR 필요) / 2 pdfplumber 없음·입출력 오류·암호 걸린 파일
"""
import sys

for _stream in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

import argparse
import re
from collections import Counter
from pathlib import Path

EDGE_RATIO = 0.09          # 쪽 높이의 위·아래 9%를 머리말·꼬리말 자리로 본다
HEADING_RATIO = 1.15       # 본문 글자 크기의 1.15배 이상이면 제목 줄로 본다
HEADING_MAX_CHARS = 80
RESTRICT_RE = re.compile(
    r"무단|배포\s*금지|전재|복제\s*금지|대외비|내부용|회원\s*한정|저작권|confidential|copyright|©|all rights reserved",
    re.IGNORECASE,
)
PAGE_NUMBER_RE = re.compile(
    r"^[\s\-–—·|()\[\]<>]*(?:page\s*|p\.\s*|쪽\s*)?\d{1,4}(?:\s*(?:/|of|쪽 중)\s*\d{1,4})?(?:\s*쪽)?[\s\-–—·|()\[\]<>]*$",
    re.IGNORECASE,
)


def normalize(text):
    """되풀이 판정용 문구: 숫자는 #으로, 공백은 하나로."""
    return re.sub(r"\s+", " ", re.sub(r"\d+", "#", text)).strip().lower()


def is_page_number(text):
    return PAGE_NUMBER_RE.match(text.strip()) is not None


def find_repeated(pages):
    """pages: 쪽별 항목 목록. 가장자리 줄 가운데 두 쪽 이상에 나오는 문구(정규화)를 돌려준다."""
    seen = Counter()
    for items in pages:
        keys = {normalize(it["text"]) for it in items if it["kind"] == "line" and it["edge"]}
        seen.update(k for k in keys if k)
    return {k for k, n in seen.items() if n >= 2}


def strip_repeated(pages, keep_repeated=False):
    """되풀이 머리말·꼬리말과 쪽 번호 줄을 걷어낸다. (걷어낸 줄 수, 남긴 배포 제한 문구 목록)을 돌려준다."""
    repeated = set() if keep_repeated else find_repeated(pages)
    removed = 0
    kept_notices = []      # (쪽, 문구)
    notice_seen = set()
    for page_no, items in enumerate(pages, 1):
        out = []
        for it in items:
            if it["kind"] != "line":
                out.append(it)
                continue
            text = it["text"].strip()
            key = normalize(text)
            if RESTRICT_RE.search(text):
                if key in notice_seen and (key in repeated):
                    removed += 1
                    continue
                if key not in notice_seen:
                    notice_seen.add(key)
                    kept_notices.append((page_no, text))
                out.append(it)
                continue
            if it["edge"] and not keep_repeated and (key in repeated or is_page_number(text)):
                removed += 1
                continue
            out.append(it)
        items[:] = out
    return removed, kept_notices


def cell_text(value):
    if value is None:
        return ""
    text = str(value).replace("\r", "").strip()
    text = text.replace("|", "\\|")
    return "<br>".join(part.strip() for part in text.split("\n") if part.strip())


def table_to_md(rows):
    """pdfplumber 표(행 목록)를 마크다운 표 줄 목록으로 바꾼다. 표로 볼 수 없으면 None."""
    rows = [[cell_text(c) for c in row] for row in rows if row is not None]
    rows = [r for r in rows if any(r)]
    if not rows:
        return None
    width = max(len(r) for r in rows)
    if width < 2 or len(rows) < 2:
        return None
    rows = [r + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "|".join(["---"] * width) + "|"]
    out.extend("| " + " | ".join(r) + " |" for r in rows[1:])
    return out


def render(pages, body_size=None):
    """쪽별 항목을 마크다운 줄 목록으로 바꾼다."""
    out = []
    for page_no, items in enumerate(pages, 1):
        if out:
            out.append("")
        out.append("<!-- p.{} -->".format(page_no))
        previous = None
        for it in items:
            if it["kind"] == "table":
                out.append("")
                out.extend(it["rows"])
                out.append("")
                previous = "table"
                continue
            text = it["text"].strip()
            if not text:
                continue
            size = it.get("size")
            if (body_size and size and size >= body_size * HEADING_RATIO
                    and len(text) <= HEADING_MAX_CHARS and not text.startswith("#")):
                out.append("")
                out.append("## " + text)
                out.append("")
                previous = "heading"
                continue
            out.append(text)
            previous = "line"
        while out and out[-1] == "":
            out.pop()
    # 빈 줄이 잇달아 나오지 않게 한다
    cleaned = []
    for line in out:
        if line == "" and cleaned and cleaned[-1] == "":
            continue
        cleaned.append(line)
    return cleaned


def read_pdf(path):
    """PDF를 읽어 (쪽별 항목 목록, 본문 글자 크기, 표 수, 표가 있는 쪽, 글자 없는 쪽)을 돌려준다."""
    import pdfplumber

    pages, sizes = [], Counter()
    table_count, table_pages, empty_pages = 0, [], []
    with pdfplumber.open(str(path)) as pdf:
        for page_no, page in enumerate(pdf.pages, 1):
            items = []
            boxes = []
            for table in page.find_tables():
                rows = table_to_md(table.extract())
                if rows is None:
                    continue
                boxes.append(table.bbox)
                items.append({"kind": "table", "top": table.bbox[1], "rows": rows})
            if boxes:
                table_count += len(boxes)
                table_pages.append(page_no)

            def outside(obj, _boxes=tuple(boxes)):
                if obj.get("object_type") != "char":
                    return True
                x = (obj["x0"] + obj["x1"]) / 2
                y = (obj["top"] + obj["bottom"]) / 2
                return not any(b[0] <= x <= b[2] and b[1] <= y <= b[3] for b in _boxes)

            body = page.filter(outside) if boxes else page
            height = float(page.height) or 1.0
            for line in body.extract_text_lines(return_chars=True):
                text = (line.get("text") or "").strip()
                if not text:
                    continue
                chars = line.get("chars") or []
                line_sizes = [round(float(c.get("size") or 0), 1) for c in chars if (c.get("text") or "").strip()]
                size = max(set(line_sizes), key=line_sizes.count) if line_sizes else None
                if size:
                    sizes[size] += len(line_sizes)
                top, bottom = float(line["top"]), float(line["bottom"])
                edge = bottom <= height * EDGE_RATIO or top >= height * (1 - EDGE_RATIO)
                items.append({"kind": "line", "top": top, "text": text, "size": size, "edge": edge})
            items.sort(key=lambda it: it["top"])
            if not items:
                empty_pages.append(page_no)
            pages.append(items)
    body_size = sizes.most_common(1)[0][0] if sizes else None
    return pages, body_size, table_count, table_pages, empty_pages


def page_ranges(numbers):
    """[1,2,3,7] → '1~3, 7'"""
    out, start, prev = [], None, None
    for n in numbers:
        if start is None:
            start = prev = n
        elif n == prev + 1:
            prev = n
        else:
            out.append((start, prev))
            start = prev = n
    if start is not None:
        out.append((start, prev))
    return ", ".join(str(a) if a == b else "{}~{}".format(a, b) for a, b in out)


def main():
    ap = argparse.ArgumentParser(description="PDF → 쪽 표시·표가 있는 마크다운")
    ap.add_argument("input", help="원본 PDF 경로")
    ap.add_argument("-o", "--output", required=True, help="출력 마크다운 경로")
    ap.add_argument("--force", action="store_true", help="출력 파일이 있으면 덮어쓰기")
    ap.add_argument("--keep-repeated", action="store_true", help="되풀이 머리말·꼬리말과 쪽 번호 줄을 걷어내지 않는다")
    args = ap.parse_args()

    src, dst = Path(args.input), Path(args.output)
    if not src.is_file():
        sys.stderr.write("원본 파일이 없습니다: {}\n".format(src))
        sys.exit(2)
    if dst.exists() and not args.force:
        sys.stderr.write("출력 파일이 이미 있습니다: {} (덮어쓰려면 --force)\n".format(dst))
        sys.exit(2)
    try:
        import pdfplumber  # noqa: F401
    except ImportError:
        sys.stderr.write(
            "pdfplumber가 설치되어 있지 않습니다. 사용자 승인 후 설치하세요:\n"
            "  python -m pip install pdfplumber\n"
        )
        sys.exit(2)

    try:
        pages, body_size, table_count, table_pages, empty_pages = read_pdf(src)
    except Exception as exc:  # 암호 걸린 파일, 손상된 파일 등
        sys.stderr.write("PDF를 읽지 못했습니다 ({}): {}\n".format(type(exc).__name__, exc))
        sys.exit(2)

    if not pages or len(empty_pages) == len(pages):
        sys.stderr.write("글자를 추출할 수 없는 PDF입니다 (스캔본으로 보임, OCR 필요). 파일을 만들지 않았습니다.\n")
        sys.exit(1)

    removed, notices = strip_repeated(pages, keep_repeated=args.keep_repeated)
    lines = render(pages, body_size)
    text = "\n".join(lines) + "\n"
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(text, encoding="utf-8", newline="\n")
    except OSError as exc:
        sys.stderr.write("저장 실패: {}\n".format(exc))
        sys.exit(2)

    print("저장: {}".format(dst))
    print("쪽 {}개 (쪽 표시 {}개) / 글자 수 {:,}".format(len(pages), len(pages), len(text)))
    print("표 {}개{}".format(table_count, " (p.{})".format(page_ranges(table_pages)) if table_pages else ""))
    print("걷어낸 머리말·꼬리말·쪽 번호 줄 {}개".format(removed))
    if empty_pages:
        print("글자가 없는 쪽: p.{} (그림·스캔 쪽일 수 있음)".format(page_ranges(empty_pages)))
    for page_no, notice in notices[:5]:
        print("배포 제한·저작권 문구 (p.{}): {}".format(page_no, notice[:80]))
    if len(text) > 30000:
        print("약 30,000자를 넘음 — 장 단위로 파트를 나눈다 (ingest 2절).")
    print("표 구조가 풀렸는지는 이 스크립트가 판정하지 못한다. 표가 있는 쪽은 발췌 때 원본과 대조한다.")


if __name__ == "__main__":
    main()
