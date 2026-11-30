#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIS Flow Harness — 노후 자료 점검 (결정론적 날짜 비교).

INDEX.md의 "내부 정책 현안"·"외부·공개 자료 아카이브"(예전 이름 "외부 사례·연수 아카이브") 표에서 `다음 검토일`이 오늘보다 이전인
문서를 찾는다. 이 스크립트는 날짜만 비교한다. 문서끼리 내용이 모순되는지는 판단하지 않는다.

규칙
- 상태가 `폐기`인 행, ID나 제목이 `(예시)`로 시작하는 행은 건너뛴다.
- `다음 검토일` 칸이 없거나 비어 있으면 그 문서 헤더의 `다음 검토일`을 쓴다.
- 헤더에도 없으면 `기준일 + 검토 주기(기본 365일)`를 검토일로 본다.
- 날짜가 YYYY-MM-DD 형식이 아니면 그 행은 판정하지 않는다.

사용
    python check_stale.py [--workspace <경로>] [--today YYYY-MM-DD] [--cycle-days 365] [--json]

종료 코드: 0 (노후 문서가 있어도 0이다. 결과는 출력으로 판단한다) / 2 (인자·워크스페이스 오류)
"""
import sys

# Windows 기본 CP949 인코딩 충돌 방지 (ARCHITECTURE.md 3절)
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

import argparse
import datetime
import json
import os
import re
from pathlib import Path

DEFAULT_CYCLE_DAYS = 365
PLACEHOLDER_PREFIX = "(예시)"
STATUS_DISCARDED = "폐기"
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SEPARATOR_RE = re.compile(r"^:?-{2,}:?$")


def find_workspace(start=None):
    """start → 상위 폴더 순으로 워크스페이스(INDEX.md + governance/)를 찾는다. 없으면 None."""
    starts = []
    if start:
        starts.append(Path(start))
    project_dir = os.environ.get("CLAUDE_PROJECT_DIR")
    if project_dir:
        starts.append(Path(project_dir))
    starts.append(Path.cwd())

    seen = set()
    for begin in starts:
        try:
            begin = begin.resolve()
        except OSError:
            continue
        for folder in (begin, *begin.parents):
            if folder in seen:
                continue
            seen.add(folder)
            if (folder / "INDEX.md").is_file() and (folder / "governance").is_dir():
                return folder
    return None


def parse_date(text):
    text = (text or "").strip()
    if not _DATE_RE.match(text):
        return None
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        return None


def split_row(line):
    line = line.strip()
    if not (line.startswith("|") and line.endswith("|")):
        return None
    return [cell.strip() for cell in line[1:-1].split("|")]


def read_index_rows(index_path):
    """INDEX.md의 모든 표 행을 {머리글: 값} 사전으로 돌려준다."""
    rows = []
    header = None
    with open(index_path, "r", encoding="utf-8-sig") as f:
        for line in f:
            cells = split_row(line)
            if cells is None:
                header = None
                continue
            if all(_SEPARATOR_RE.match(c) for c in cells if c) and any(cells):
                continue
            if header is None:
                header = cells
                continue
            if len(cells) != len(header):
                continue
            rows.append(dict(zip(header, cells)))
    return rows


_HEADER_REVIEW_RE = re.compile(r"^다음 검토일\s*:\s*(\d{4}-\d{2}-\d{2})\s*$")


def header_review_date(workspace, relpath):
    """문서 머리(--- 로 감싼 헤더)에서 `다음 검토일`을 읽는다. 없거나 읽을 수 없으면 None."""
    relpath = (relpath or "").strip()
    if not relpath:
        return None
    try:
        root = Path(workspace).resolve()
        path = (root / relpath).resolve()
        if root not in path.parents or not path.is_file():
            return None  # 워크스페이스 밖을 가리키는 경로는 읽지 않는다
        with open(path, "r", encoding="utf-8-sig") as f:
            if f.readline().strip() != "---":
                return None
            for _ in range(60):
                line = f.readline()
                if not line or line.strip() == "---":
                    break
                match = _HEADER_REVIEW_RE.match(line.strip())
                if match:
                    return parse_date(match.group(1))
    except OSError:
        return None
    return None


def find_stale(workspace, today=None, cycle_days=DEFAULT_CYCLE_DAYS):
    """검토일이 지난 문서 목록. 각 항목은 dict."""
    today = today or datetime.date.today()
    index_path = Path(workspace) / "INDEX.md"
    if not index_path.is_file():
        return []

    stale = []
    for row in read_index_rows(index_path):
        doc_id = row.get("ID", "")
        title = row.get("제목", "")
        if "기준일" not in row or not doc_id:
            continue  # 산출 보고서 표 등 대상이 아닌 표
        if doc_id.startswith(PLACEHOLDER_PREFIX) or title.startswith(PLACEHOLDER_PREFIX):
            continue
        if row.get("상태", "") == STATUS_DISCARDED:
            continue

        review = parse_date(row.get("다음 검토일", ""))
        basis = "다음 검토일"
        if review is None:
            # 예전 색인에는 `다음 검토일` 칸이 없다. 그때는 문서 헤더의 값을 쓴다.
            # (사용자가 "아직 유효"라고 답하면 스킬이 헤더의 검토일을 연장한다.)
            review = header_review_date(workspace, row.get("경로", ""))
            basis = "문서 헤더의 다음 검토일"
        if review is None:
            base = parse_date(row.get("기준일", ""))
            if base is None:
                continue
            review = base + datetime.timedelta(days=cycle_days)
            basis = "기준일 + {}일".format(cycle_days)

        if review < today:
            stale.append(
                {
                    "id": doc_id,
                    "title": title,
                    "path": row.get("경로", ""),
                    "status": row.get("상태", ""),
                    "base_date": row.get("기준일", ""),
                    "review_date": review.isoformat(),
                    "review_basis": basis,
                    "days_overdue": (today - review).days,
                }
            )
    stale.sort(key=lambda item: item["review_date"])
    return stale


def main():
    parser = argparse.ArgumentParser(description="INDEX.md에서 검토일이 지난 문서를 찾는다.")
    parser.add_argument("--workspace", help="워크스페이스 경로 (생략 시 현재 폴더와 상위 폴더에서 찾음)")
    parser.add_argument("--today", help="오늘 날짜 YYYY-MM-DD (시험용)")
    parser.add_argument("--cycle-days", type=int, default=DEFAULT_CYCLE_DAYS, help="검토 주기(일), 기본 365")
    parser.add_argument("--json", action="store_true", help="JSON으로 출력")
    args = parser.parse_args()

    workspace = find_workspace(args.workspace)
    if workspace is None:
        sys.stderr.write("워크스페이스(INDEX.md와 governance/가 있는 폴더)를 찾지 못했습니다.\n")
        sys.exit(2)

    today = None
    if args.today:
        today = parse_date(args.today)
        if today is None:
            sys.stderr.write("--today 는 YYYY-MM-DD 형식이어야 합니다.\n")
            sys.exit(2)

    stale = find_stale(workspace, today=today, cycle_days=args.cycle_days)

    if args.json:
        print(json.dumps({"workspace": str(workspace), "stale": stale}, ensure_ascii=False, indent=2))
        return

    if not stale:
        print("검토일이 지난 문서 없음")
        return
    print("검토일이 지난 문서 {}건".format(len(stale)))
    for item in stale:
        print(
            "- {id} | {title} | 상태 {status} | 기준일 {base_date} | 검토일 {review_date} ({review_basis}, {days_overdue}일 지남) | {path}".format(
                **item
            )
        )


if __name__ == "__main__":
    main()
