#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIS Flow Harness — 웹 검색 쿼리·URL 민감어 유출 차단 훅 (PreToolUse: WebSearch|WebFetch).

동작
- stdin으로 받은 훅 페이로드에서 WebSearch의 query, WebFetch의 url(경로·쿼리 파라미터 디코딩 포함)과
  prompt(페이지를 읽을 때 함께 보내는 지시문)를 꺼낸다.
- 작업 폴더(cwd)와 그 상위 폴더에서 governance/sensitive_terms.json 을 찾는다. 없으면 통과(0).
- terms(문자열)·patterns(정규식)에 걸리면 stderr로 차단 사유를 출력하고 종료 코드 2로 도구 실행을 막는다.
- allowlist에 있는 공개 기관명(KDI, KDIS 등)은 차단하지 않는다.

종료 코드
- 0: 통과
- 2: 차단 (Claude Code가 도구 실행을 중단하고 stderr를 모델에게 전달)
"""
import sys

# Windows 기본 CP949 인코딩 충돌 방지 (ARCHITECTURE.md 3절)
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

import json
import os
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote_plus

TERMS_RELPATH = Path("governance") / "sensitive_terms.json"
PLACEHOLDER_PREFIX = "(예시)"
_COMPACT_RE = re.compile(r"[\s\-_.·]+")


def normalize(text):
    """NFKC 정규화 + 소문자 + 공백 하나로."""
    text = unicodedata.normalize("NFKC", text or "").lower()
    return re.sub(r"\s+", " ", text).strip()


def compact(text):
    """띄어쓰기·하이픈·밑줄·점 차이를 무시한 비교용 문자열."""
    return _COMPACT_RE.sub("", normalize(text))


def find_terms_file(cwd):
    """cwd → 상위 폴더 순으로 governance/sensitive_terms.json 을 찾는다."""
    starts = []
    if cwd:
        starts.append(Path(cwd))
    project_dir = os.environ.get("CLAUDE_PROJECT_DIR")
    if project_dir:
        starts.append(Path(project_dir))
    starts.append(Path.cwd())

    seen = set()
    for start in starts:
        try:
            start = start.resolve()
        except OSError:
            continue
        for folder in (start, *start.parents):
            if folder in seen:
                continue
            seen.add(folder)
            candidate = folder / TERMS_RELPATH
            if candidate.is_file():
                return candidate
    return None


def extract_texts(payload):
    """검사 대상 문자열 목록 (외부로 나가는 값만)."""
    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input") or {}
    texts = []
    if tool_name == "WebSearch":
        texts.append(str(tool_input.get("query", "")))
    elif tool_name == "WebFetch":
        url = str(tool_input.get("url", ""))
        texts.append(url)
        decoded = unquote_plus(url)
        if decoded != url:
            texts.append(decoded)
        # 페이지를 읽을 때 함께 보내는 지시문도 외부로 나간다.
        texts.append(str(tool_input.get("prompt", "")))
    return [t for t in texts if t]


def load_rules(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)

    allow = {normalize(a) for a in data.get("allowlist", []) if isinstance(a, str)}
    allow_compact = {compact(a) for a in allow}

    terms = []
    for term in data.get("terms", []):
        if not isinstance(term, str):
            continue
        term = term.strip()
        if not term or term.startswith(PLACEHOLDER_PREFIX):
            continue
        if normalize(term) in allow or compact(term) in allow_compact:
            continue
        if len(compact(term)) < 2:
            continue
        terms.append(term)

    patterns = []
    for item in data.get("patterns", []):
        if isinstance(item, str):
            regex, desc = item, item
        elif isinstance(item, dict):
            regex, desc = item.get("regex", ""), item.get("description") or item.get("regex", "")
        else:
            continue
        if not regex or regex.startswith(PLACEHOLDER_PREFIX) or str(desc).startswith(PLACEHOLDER_PREFIX):
            continue
        try:
            patterns.append((re.compile(regex, re.IGNORECASE), desc))
        except re.error as exc:
            raise ValueError("patterns 정규식 오류: {!r} ({})".format(regex, exc))
    return terms, patterns


def check(texts, terms, patterns):
    hits = []
    norm_texts = [normalize(t) for t in texts]
    compact_texts = [compact(t) for t in texts]
    for term in terms:
        nt, ct = normalize(term), compact(term)
        if any(nt in t for t in norm_texts) or any(ct in t for t in compact_texts):
            hits.append("민감어 '{}'".format(term))
    for regex, desc in patterns:
        if any(regex.search(t) for t in texts) or any(regex.search(t) for t in norm_texts):
            hits.append("민감 패턴 '{}'".format(desc))
    return hits


def block(message):
    sys.stderr.write(message.rstrip() + "\n")
    sys.exit(2)


def main():
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        # 페이로드를 해석할 수 없으면 판단 근거가 없으므로 통과시키고 경고만 남긴다.
        sys.stderr.write("[kdis-flow-harness] 훅 입력을 해석하지 못해 검사를 건너뜁니다.\n")
        sys.exit(0)

    texts = extract_texts(payload)
    if not texts:
        sys.exit(0)

    terms_file = find_terms_file(payload.get("cwd"))
    if terms_file is None:
        sys.exit(0)

    try:
        terms, patterns = load_rules(terms_file)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        # 민감어 목록이 깨졌으면 안전하게 차단한다 (fail-closed).
        block(
            "[kdis-flow-harness] 민감어 목록을 읽지 못해 웹 요청을 차단했습니다.\n"
            "- 파일: {}\n- 오류: {}\n"
            "사용자에게 governance/sensitive_terms.json 형식을 고쳐 달라고 알리세요.".format(terms_file, exc)
        )

    hits = check(texts, terms, patterns)
    if not hits:
        sys.exit(0)

    tool = payload.get("tool_name", "웹 도구")
    block(
        "[kdis-flow-harness] {} 요청을 차단했습니다: 외부로 나가는 검색어/URL/지시문에 내부 미공개 정보가 포함되어 있습니다.\n"
        "- 감지: {}\n"
        "- 기준: {}\n"
        "내부 사업명·안건명·대외비 수치를 빼고, 일반화된 학술·정책 키워드로 다시 검색하세요.\n"
        "예) '<내부 사업명> 해외 사례' → 'graduate school teaching innovation policy case study'".format(
            tool, ", ".join(hits), terms_file
        )
    )


if __name__ == "__main__":
    main()
