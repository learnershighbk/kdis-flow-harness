#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIS Flow Harness — 검토자를 부르기 전에 report.md의 기계적 조건을 보는 사전 점검.

검토자(critic-evaluator)가 매 회차 모델로 확인하는 조건 가운데 기계적으로 판정할 수 있는 것을 먼저 본다.
여기서 걸리는 것을 미리 고치면 검토 회차가 준다. 내용의 옳고 그름은 판정하지 않는다. 검토를 대신하지 않는다.
파일을 고치지 않는다.

사용법
    python report_precheck.py <보고서 폴더>

[오류] (고친 뒤 검토자를 부른다)
  - 머리말 줄(유형·작성일·분량 목표·요청 산출물·근거 표기)이 없거나 유형 값이 틀림
  - ①~④ 절이 없음
  - 출처 대장(sources/citations.md)이 없거나, 본문의 코드가 대장에 없음
  - 본문의 [S-nn]에 해당하는 sources/ 파일이 없음, 발췌 실패 기록을 근거로 씀
  - 요청 산출물에 개정(안)이 있는데 ⑤ 절·"작성자 초안" 줄·5.3 표가 없음, 전문의 [선택 n]과 5.2 표가 맞지 않음
[경고] (고칠 수 있으면 고친다)
  - `인용 검증: 요약 경유` 출처를 따옴표로 직접 인용함, 요약 경유 안내 문장이 없음
  - 근거 코드가 문장 속 명사처럼 쓰임
  - 경량 브리프가 분량 기준(60줄)의 1.5배를 넘음

종료 코드: 0 오류 없음(경고는 있을 수 있음) / 1 오류 있음 / 2 입출력 오류
"""
import sys

for _stream in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

import argparse
import re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cite_footnotes as cf  # noqa: E402

TYPES = ("경량 브리프", "표준 벤치마킹 기획서", "심층 개편안")
HEADER_KEYS = ("유형", "작성일", "분량 목표", "요청 산출물", "근거 표기")
SECTIONS = (
    ("①", r"현황|문제"),
    ("②", r"사례"),
    ("③", r"제약|환경|여건"),
    ("④", r"실행 ?방안|추진 ?방안|제언"),
)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
QUOTE_RE = re.compile(r"[\"“][^\"”]{8,}[\"”]")
CHOICE_RE = re.compile(r"\[선택\s*(\d+)\]")
CHOICE_ROW_RE = re.compile(r"^\|\s*선택\s*(\d+)\s*\|")
BRIEF_LINES = 60


def body_lines(lines):
    """코드 블록 밖의 (줄 번호, 글)."""
    out, in_fence = [], False
    for no, raw in enumerate(lines, 1):
        if cf.FENCE_RE.match(raw):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append((no, raw))
    return out


def headings(lines):
    return [(no, len(m.group(1)), m.group(2).strip())
            for no, raw in body_lines(lines) for m in [HEADING_RE.match(raw)] if m]


def section_range(heads, total, predicate):
    """predicate에 맞는 첫 제목의 (시작 줄, 끝 줄). 없으면 None."""
    for k, (no, level, text) in enumerate(heads):
        if predicate(text):
            end = total
            for no2, level2, _ in heads[k + 1:]:
                if level2 <= level:
                    end = no2 - 1
                    break
            return no, end
    return None


def main():
    ap = argparse.ArgumentParser(description="report.md 사전 점검 (검토자 호출 전)")
    ap.add_argument("folder", help="보고서 폴더 (report.md와 sources/가 있는 곳)")
    args = ap.parse_args()

    folder = Path(args.folder)
    report = folder / "report.md"
    try:
        lines = report.read_text(encoding="utf-8-sig").splitlines()
    except OSError as exc:
        sys.stderr.write("report.md를 읽지 못했습니다: {}\n".format(exc))
        sys.exit(2)

    errors, warnings = [], []
    heads = headings(lines)
    numbered = body_lines(lines)

    # 1. 머리말
    header = {}
    for _, raw in numbered[:25]:
        m = re.match(r"^\s*-\s*([^:：]+)[:：]\s*(.*)$", raw)
        if m and m.group(1).strip() in HEADER_KEYS:
            header.setdefault(m.group(1).strip(), m.group(2).strip())
    for key in HEADER_KEYS:
        if key not in header:
            errors.append("머리말에 `- {}:` 줄이 없음".format(key))
    kind = header.get("유형", "")
    if kind and not any(kind.startswith(t) for t in TYPES):
        errors.append("머리말의 유형이 {} 중 하나가 아님 — '{}'".format(" / ".join(TYPES), kind[:30]))

    # 2. 논리 골격
    for mark, words in SECTIONS:
        if not any(mark in text or re.search(words, text) for _, _, text in heads):
            errors.append("{} 절 제목이 없음".format(mark))

    # 3. 출처 대장과 sources/
    ledger = {}
    ledger_path = folder / "sources" / "citations.md"
    codes = cf.document_codes(lines)
    if not ledger_path.exists():
        errors.append("출처 대장 sources/citations.md가 없음")
    else:
        try:
            ledger = cf.read_ledger(ledger_path)
        except cf.SpecError as exc:
            errors.append(str(exc).replace("\n", " "))
        else:
            missing = [c for c in codes if c not in ledger]
            if missing:
                errors.append("대장에 없는 코드 {}개: {}".format(len(missing), ", ".join(missing)))
    summarized = set()
    for code in codes:
        if not code.startswith("S-"):
            continue
        files = sorted((folder / "sources").glob(code + "_*.md")) + sorted((folder / "sources").glob(code + ".md"))
        if not files:
            errors.append("[{}]에 해당하는 sources/ 파일이 없음".format(code))
            continue
        text = files[0].read_text(encoding="utf-8-sig", errors="replace")
        if "발췌 실패" in text.splitlines()[0] if text.strip() else False:
            errors.append("[{}]은 발췌 실패 기록인데 본문에서 근거로 씀".format(code))
        if re.search(r"인용 검증\s*[:：]\s*요약 경유", text):
            summarized.add(code)

    # 4. 요약 경유 출처
    if summarized:
        if not any("요약 도구" in raw for _, raw in numbered):
            warnings.append("요약 경유 출처 {}건이 있는데 머리말 아래 안내 문장(\"… 요약 도구를 거쳐 읽어 …\")이 없음".format(len(summarized)))
        for no, raw in numbered:
            if QUOTE_RE.search(raw) and summarized.intersection(cf.codes_in(raw)):
                warnings.append("{}행: 요약 경유 출처({})를 따옴표로 직접 인용함 — 풀어 쓸 것".format(
                    no, ", ".join(sorted(summarized.intersection(cf.codes_in(raw))))))

    # 5. 개정(안)
    if "개정(안)" in header.get("요청 산출물", ""):
        span = section_range(heads, len(lines), lambda t: "⑤" in t or t.startswith("개정(안)"))
        if span is None:
            errors.append("요청 산출물에 개정(안)이 있는데 ⑤ 개정(안) 절이 없음")
        else:
            sect = [(no, raw) for no, raw in numbered if span[0] <= no <= span[1]]
            if not any("작성자 초안" in raw for _, raw in sect):
                errors.append("⑤ 절에 \"작성자 초안\" 안내 줄이 없음")
            sub = [(no, text) for no, _, text in heads if span[0] < no <= span[1]]
            reasons = [no for no, text in sub if "사유" in text]
            choices_head = [no for no, text in sub if "선택 사항" in text]
            if not reasons:
                errors.append("⑤에 조항별 개정 사유·근거 표(5.3) 제목이 없음")
            if not choices_head:
                errors.append("⑤에 선택 사항(5.2) 제목이 없음")
            else:
                cut = choices_head[0]
                used = {int(n) for no, raw in sect if no < cut for n in CHOICE_RE.findall(raw)}
                listed = {int(m.group(1)) for no, raw in sect if no > cut for m in [CHOICE_ROW_RE.match(raw.strip())] if m}
                if used - listed:
                    errors.append("전문의 [선택 n] 가운데 선택 사항 표에 없는 번호: {}".format(
                        ", ".join(str(n) for n in sorted(used - listed))))
                if listed - used:
                    errors.append("선택 사항 표에는 있는데 전문에 없는 번호: {}".format(
                        ", ".join(str(n) for n in sorted(listed - used))))

    # 6. 근거 코드의 명사 자리
    probe = cf.Converter(ledger, mode="endnote")
    for no, raw in numbered:
        if not raw.lstrip().startswith("|"):
            probe._check_noun_use(raw, no)
    for no, text in probe.suspects:
        warnings.append("{}행: 근거 코드가 문장 속 명사처럼 쓰임 — '{}'".format(no, text[:50]))

    # 7. 경량 브리프 분량
    if kind.startswith("경량 브리프"):
        count = sum(1 for raw in lines if raw.strip())
        if count > BRIEF_LINES * 1.5:
            warnings.append("경량 브리프인데 빈 줄을 뺀 분량이 {}줄 (기준 약 {}줄의 1.5배 초과)".format(count, BRIEF_LINES))

    for text in errors:
        print("[오류] " + text)
    for text in warnings:
        print("[경고] " + text)
    print("사전 점검: 오류 {}건, 경고 {}건 (본문 코드 {}개, 대장 {}개)".format(
        len(errors), len(warnings), len(codes), len(ledger)))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
