#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIS Flow Harness — 근거 코드([S-01] 등)를 각주 원고([^n])로 바꾸는 공통 변환기.

report.md(와 그것을 재구성한 report.hwpx.md·report.docx.md)는 근거 코드를 그대로 둔다.
이 스크립트가 출처 대장(sources/citations.md)을 읽어 코드를 바꾼 "각주 원고"를 만들고,
hwpx·docx·html 스킬이 그 원고로 출력물을 만든다. 입력 파일은 고치지 않는다.

사용법
    python cite_footnotes.py <입력.md> --citations <sources/citations.md> -o <각주 원고.md>
        [--style markdown|gaejosik] [--mode footnote|endnote|summary] [--external]
        [--check-against <report.md>] [--strict-coverage] [--force]
    python cite_footnotes.py <report.md> --citations <sources/citations.md> --check

    -o 예: <보고서 폴더>/report.fn.md(html), report.docx.fn.md(docx), report.hwpx.fn.md(hwpx).
    각주 원고는 중간 파일이다. 호출한 스킬이 마지막 점검을 통과하면 지운다.

공통 규칙
  - 표 칸에는 번호를 달지 않는다. 칸의 코드를 지우고 표 아래에 `※ 자료:` 한 줄을 둔다.
    코드만 있던 근거·출처 칸은 없앤다.
  - 문서 끝에 참고 자료 목록(외부 자료 → 현행 규정 → 내부 자료)을 붙인다.
  - --external: 구분이 `내부`인 항목은 이름·코드 대신 "내부 자료"로만 적는다(외부 배포본).
  - 머리말의 `- 근거 표기: …` 안내 줄은 코드 표기를 설명하는 줄이다. 근거로 세지 않고 출력에서 뺀다.

--mode footnote (기본, html용): 쪽 각주
  - 한 자리에 붙어 있는 코드들([S-02][S-06])은 각주 하나로 묶는다. 각주 번호는 나온 순서대로다.
  - 각주 문구 끝에 코드를 남긴다(추적용). 같은 묶음이 다시 나오면 "앞의 각주 n 참조"로 줄인다.

--mode endnote (docx·hwpx용): 출처 번호 미주
  - 번호는 출처마다 하나로 고정한다. 참고 자료 목록의 순서가 곧 번호다. 같은 출처는 어디서든 같은 번호다.
  - 본문에는 `[^k]` 표시를 두고 그 내용(`[^k]: 4,5,7`)에 출처 번호를 적는다. 조판 단계가 이것을
    위첨자 번호로 바꾼다(쪽 각주를 만들지 않는다). 한 자리에 출처가 여럿이면 쉼표로 묶고,
    같은 문단에서 이미 나온 번호는 생략한다.
  - 출력에 근거 코드를 남기지 않는다. 표 아래 자료 줄은 "출처명ⁿ", 참고 자료 목록은 `[n] 문구`다.
  - 코드가 문장 속 명사 자리에 쓰인 것으로 보이는 줄은 [경고]로 알린다(코드를 지우면 문장이 깨진다).

--mode summary (1쪽 요약용): 번호 없이 코드를 모두 지우고 끝에 `※ 주요 출처:` 한 줄만 둔다.

출처 대장 형식 (draft가 만든다)
    | 코드 | 짧은 이름 | 각주 문구 | 구분 |
    | S-01 | ○○대(2024) | ○○대, 「…」(2024), https://… (접근일 2026-11-30) | 외부 |
  구분: 외부 | 현행 규정 | 내부

종료 코드: 0 성공 / 1 규격 위반(대장에 없는 코드, 대장 형식 오류, 빠진 코드) / 2 입출력 오류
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

KINDS = ("외부", "현행 규정", "내부")
KIND_TITLES = {"외부": "외부 자료", "현행 규정": "현행 규정", "내부": "내부 자료"}
INTERNAL_LABEL = "내부 자료"
PLACEHOLDER_PREFIX = "(예시)"

_CODE = r"(?:S-\d+|ISS-\d+|ARC-\d+|profile|constraints|glossary)"
_BRACKET = (
    r"\[(?:INDEX:\s*)?" + _CODE + r"(?:\s*[,·]\s*" + _CODE + r")*\]"
    r"|\[context/(?:profile|constraints|glossary)\.md\]"
)
CODE_RE = re.compile(_CODE)
# 붙어 있는 코드 묶음. 앞의 공백까지 함께 잡아 각주 표시가 낱말에 붙게 한다.
RUN_RE = re.compile(r"[ \t]*(?:" + _BRACKET + r")(?:[ \t]*[,·]?[ \t]*(?:" + _BRACKET + r"))*")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
CELL_SPLIT_RE = re.compile(r"(?<!\\)\|")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE_RE = re.compile(r"(`[^`]*`)")
SOURCE_HEADERS = {"근거", "출처", "근거 번호", "근거번호", "자료"}
# 머리말의 근거 표기 안내 줄. 코드 표기를 설명하는 줄이라 근거로 세지 않고, 출력물에는 싣지 않는다.
LEGEND_RE = re.compile(r"^\s*[-*]?\s*근거 표기\s*[:：]")
ENDNOTE_GUIDE ="본문의 위첨자 번호는 아래 목록 번호와 같음"
HANGUL_RE = re.compile(r"[가-힣]")


class SpecError(Exception):
    """규격 위반 (종료 코드 1)."""


def codes_in(text):
    """글에 나온 근거 코드를 나온 순서대로(중복 포함) 돌려준다."""
    found = []
    for run in RUN_RE.finditer(text):
        found.extend(CODE_RE.findall(run.group(0)))
    return found


def unique(seq):
    seen, out = set(), []
    for item in seq:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def split_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip() for c in CELL_SPLIT_RE.split(s)]


def is_table_start(lines, i):
    return (
        lines[i].lstrip().startswith("|")
        and i + 1 < len(lines)
        and TABLE_SEP_RE.match(lines[i + 1]) is not None
        and "|" in lines[i + 1]
    )


def sort_key(code):
    m = re.match(r"([A-Za-z]+)-(\d+)$", code)
    if m:
        return (0, m.group(1), int(m.group(2)))
    return (1, code, 0)


def read_ledger(path):
    """출처 대장을 읽어 {코드: (짧은 이름, 각주 문구, 구분)}을 돌려준다."""
    try:
        lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    except OSError as exc:
        sys.stderr.write("출처 대장을 읽지 못했습니다: {}\n".format(exc))
        sys.exit(2)
    ledger, problems = {}, []
    for no, line in enumerate(lines, 1):
        if not line.lstrip().startswith("|") or TABLE_SEP_RE.match(line):
            continue
        cells = split_row(line)
        if not cells or cells[0] in ("코드", "") or cells[0].startswith(PLACEHOLDER_PREFIX):
            continue
        code = cells[0].strip("[]` ")
        if not CODE_RE.fullmatch(code):
            problems.append("{}행: 코드 형식이 아님 — '{}'".format(no, cells[0]))
            continue
        if len(cells) < 4:
            problems.append("{}행: 칸이 모자람 (코드 | 짧은 이름 | 각주 문구 | 구분) — {}".format(no, code))
            continue
        short, text, kind = cells[1], cells[2], cells[3]
        if kind not in KINDS:
            problems.append("{}행: 구분은 {} 중 하나여야 함 — {} '{}'".format(no, " / ".join(KINDS), code, kind))
            continue
        if not short or not text:
            problems.append("{}행: 짧은 이름이나 각주 문구가 비어 있음 — {}".format(no, code))
            continue
        if code in ledger:
            problems.append("{}행: 코드가 두 번 나옴 — {}".format(no, code))
            continue
        ledger[code] = (short, text.replace("\\|", "|"), kind)
    if problems:
        raise SpecError("출처 대장 형식 오류\n  " + "\n  ".join(problems))
    return ledger


class Converter:
    def __init__(self, ledger, mode="footnote", style="markdown", external=False):
        self.ledger = ledger
        self.mode = mode
        self.style = style
        self.external = external
        self.notes = []          # 각주 문구 (번호 순)
        self.first_note = {}     # 코드 묶음 → 처음 나온 각주 번호
        self.used = []           # 쓰인 코드 (순서대로)
        self.missing = []        # 대장에 없는 코드
        self.table_notes = 0
        self.dropped_columns = 0
        self.numbers = {}        # endnote: 코드 → 출처 번호
        self.suspects = []       # endnote: 코드가 명사 자리에 쓰인 것으로 보이는 줄 (줄 번호, 글)

    def assign_numbers(self, codes):
        """endnote: 쓰인 코드에 참고 자료 목록 순서(구분 → 코드 순)로 출처 번호를 매긴다.
        외부 배포본의 내부 항목은 번호 하나를 함께 쓴다."""
        number = 0
        for kind in KINDS:
            group = sorted((c for c in codes if c in self.ledger and self.ledger[c][2] == kind), key=sort_key)
            if not group:
                continue
            if self.external and kind == "내부":
                number += 1
                for code in group:
                    self.numbers[code] = number
                continue
            for code in group:
                number += 1
                self.numbers[code] = number

    # --- 문구 ---
    def _known(self, codes):
        known = []
        for code in codes:
            if code in self.ledger:
                known.append(code)
            elif code not in self.missing:
                self.missing.append(code)
        self.used.extend(known)
        return known

    def _hidden(self, code):
        return self.external and self.ledger[code][2] == "내부"

    def _join(self, codes, field, with_code, sep):
        """코드 목록을 문구로 잇는다. 외부 배포본의 내부 항목은 '내부 자료' 하나로 모은다."""
        parts, internal = [], False
        for code in codes:
            if self._hidden(code):
                internal = True
                continue
            label = self.ledger[code][field]
            parts.append("{} [{}]".format(label, code) if with_code else label)
        if internal:
            parts.append(INTERNAL_LABEL)
        return sep.join(parts)

    def _note_marker(self, codes):
        key = tuple(codes)
        number = len(self.notes) + 1
        if key in self.first_note:
            shown = "".join("[{}]".format(c) for c in codes if not self._hidden(c))
            text = "앞의 각주 {} 참조".format(self.first_note[key]) + (" " + shown if shown else "")
        else:
            self.first_note[key] = number
            text = self._join(codes, 1, True, "; ")
        self.notes.append(text)
        return "[^{}]".format(number)

    def _number_marker(self, codes, shown=None):
        """endnote: 출처 번호 표시. shown은 같은 문단에서 이미 나온 번호(생략 대상)."""
        numbers = sorted({self.numbers[c] for c in codes})
        if shown is not None:
            numbers = [n for n in numbers if n not in shown]
            shown.update(numbers)
        if not numbers:
            return ""
        self.notes.append(",".join(str(n) for n in numbers))
        return "[^{}]".format(len(self.notes))

    def _check_noun_use(self, text, line_no):
        """코드가 문장 속 명사처럼 쓰인 자리를 찾는다(지우면 문장이 깨진다)."""
        for k, piece in enumerate(INLINE_CODE_RE.split(text)):
            if k % 2 == 1:
                continue
            for m in RUN_RE.finditer(piece):
                before = piece[:m.start()].rstrip()
                after = piece[m.end():]
                rest = after.strip()
                if (
                    HANGUL_RE.match(after)                                   # [ISS-01]의 …
                    or before.endswith((":", "："))                           # 커리큘럼: [ISS-01]
                    or (before.endswith(("은", "는", "을", "를")) and (not rest or rest[0] in ".,;)"))
                ):
                    self.suspects.append((line_no, text.strip()))
                    return

    # --- 줄 단위 변환 ---
    def _replace_runs(self, text, make):
        out = []
        for k, piece in enumerate(INLINE_CODE_RE.split(text)):
            if k % 2 == 1:  # `코드 표기` 안은 건드리지 않는다
                out.append(piece)
                continue
            out.append(RUN_RE.sub(lambda m: make(unique(CODE_RE.findall(m.group(0)))), piece))
        return "".join(out)

    def line(self, text, line_no=0):
        shown = set()

        def make(codes):
            known = self._known(codes)
            if not known or self.mode == "summary":
                return ""
            if self.mode == "endnote":
                return self._number_marker(known, shown)
            return self._note_marker(known)

        if self.mode == "endnote":
            self._check_noun_use(text, line_no)
        return self._replace_runs(text, make)

    def _table_sources(self, codes):
        """endnote: 표 아래 자료 줄 — "출처명ⁿ, 출처명ⁿ"."""
        parts, internal = [], []
        for code in sorted(codes, key=lambda c: self.numbers[c]):
            if self._hidden(code):
                internal.append(code)
                continue
            parts.append(self.ledger[code][0] + self._number_marker([code]))
        if internal:
            parts.append(INTERNAL_LABEL + self._number_marker(internal[:1]))
        return ", ".join(parts)

    def table(self, rows):
        """rows: 표의 원문 줄 목록(머리글, 구분선, 본문...). 바꾼 줄 목록을 돌려준다."""
        collected = []

        def make(codes):
            collected.extend(self._known(codes))
            return ""

        header = split_row(rows[0])
        sep = split_row(rows[1])
        body = [split_row(r) for r in rows[2:]]
        had_code = [False] * len(header)
        new_body = []
        for row in body:
            new_row = []
            for idx, cell in enumerate(row):
                cleaned = self._replace_runs(cell, make).strip()
                if cleaned != cell.strip() and idx < len(had_code):
                    had_code[idx] = True
                new_row.append(cleaned)
            new_body.append(new_row)
        header = [self._replace_runs(c, make).strip() for c in header]

        # 코드만 있던 근거·출처 칸은 없앤다
        drop = set()
        for idx, name in enumerate(header):
            if name in SOURCE_HEADERS and had_code[idx] and all(
                (row[idx] if idx < len(row) else "") == "" for row in new_body
            ):
                drop.add(idx)
        if len(drop) >= len(header):
            drop = set()
        self.dropped_columns += len(drop)

        def fmt(cells):
            kept = [c for i, c in enumerate(cells) if i not in drop]
            return "| " + " | ".join(kept) + " |"

        out = [fmt(header), fmt((sep + ["---"] * len(header))[: len(header)])]
        out.extend(fmt((row + [""] * len(header))[: max(len(header), len(row))]) for row in new_body)
        codes = unique(collected)
        if codes and self.mode != "summary":
            self.table_notes += 1
            out.append("")
            if self.mode == "endnote":
                out.append("※ 자료: " + self._table_sources(codes))
            else:
                out.append("※ 자료: " + self._join(codes, 0, True, ", "))
        return out

    # --- 문서 전체 ---
    def convert(self, lines):
        out, i, in_fence = [], 0, False
        while i < len(lines):
            raw = lines[i]
            if FENCE_RE.match(raw):
                in_fence = not in_fence
                out.append(raw)
                i += 1
                continue
            if in_fence:
                out.append(raw)
                i += 1
                continue
            if LEGEND_RE.match(raw):
                i += 1
                continue
            if is_table_start(lines, i):
                j = i + 2
                while j < len(lines) and lines[j].lstrip().startswith("|"):
                    j += 1
                out.extend(self.table(lines[i:j]))
                i = j
                continue
            out.append(self.line(raw, i + 1))
            i += 1

        while out and not out[-1].strip():
            out.pop()
        used = unique(self.used)
        if self.mode == "summary":
            if used:
                out += ["", "※ 주요 출처: " + self._join(used, 0, False, ", ")]
        else:
            out += self._references(used)
            if self.notes:
                out.append("")
                out.extend("[^{}]: {}".format(n, text) for n, text in enumerate(self.notes, 1))
        return out

    def _references(self, used):
        if not used:
            return []
        gaejosik = self.style == "gaejosik"
        endnote = self.mode == "endnote"
        out = ["", "## 참고 자료"]
        if endnote:
            out += ["", ("※ " if gaejosik else "") + ENDNOTE_GUIDE]
        for kind in KINDS:
            codes = sorted((c for c in used if self.ledger[c][2] == kind), key=sort_key)
            if not codes:
                continue
            out.append("")
            if self.external and kind == "내부":
                line = "내부 자료 {}건 (외부 배포본에는 목록을 싣지 않음)".format(len(codes))
                if endnote:
                    line = "[{}] {}".format(self.numbers[codes[0]], line)
                out.append("□ " + line if gaejosik else line)
                continue
            out.append("□ " + KIND_TITLES[kind] if gaejosik else "**" + KIND_TITLES[kind] + "**")
            if not gaejosik:
                out.append("")
            for code in codes:
                if endnote:
                    entry = "[{}] {}".format(self.numbers[code], self.ledger[code][1])
                else:
                    entry = "{} [{}]".format(self.ledger[code][1], code)
                out.append("  ㅇ " + entry if gaejosik else "- " + entry)
        return out


def read_lines(path):
    try:
        return Path(path).read_text(encoding="utf-8-sig").splitlines()
    except OSError as exc:
        sys.stderr.write("입력 파일을 읽지 못했습니다: {}\n".format(exc))
        sys.exit(2)


def document_codes(lines):
    """코드 블록을 뺀 본문에 나온 코드(중복 없이, 순서대로)."""
    found, in_fence = [], False
    for raw in lines:
        if FENCE_RE.match(raw):
            in_fence = not in_fence
            continue
        if in_fence or LEGEND_RE.match(raw):
            continue
        for k, piece in enumerate(INLINE_CODE_RE.split(raw)):
            if k % 2 == 0:
                found.extend(codes_in(piece))
    return unique(found)


def main():
    ap = argparse.ArgumentParser(description="근거 코드 → 각주 원고")
    ap.add_argument("input", help="근거 코드가 있는 마크다운 (report.md, report.hwpx.md 등)")
    ap.add_argument("--citations", required=True, help="출처 대장 (sources/citations.md)")
    ap.add_argument("-o", "--output", help="각주 원고 경로")
    ap.add_argument("--check", action="store_true", help="변환하지 않고 대장이 입력의 코드를 모두 갖췄는지만 본다")
    ap.add_argument("--style", choices=("markdown", "gaejosik"), default="markdown",
                    help="참고 자료 목록의 표기 (gaejosik: □·ㅇ, hwpx·docx용)")
    ap.add_argument("--mode", choices=("footnote", "endnote", "summary"), default="footnote",
                    help="footnote: 쪽 각주(html용) / endnote: 출처 번호 미주(docx·hwpx용) / "
                         "summary: 번호 없이 '주요 출처' 한 줄 (1쪽 요약용)")
    ap.add_argument("--external", action="store_true", help="외부 배포본: 내부 항목을 '내부 자료'로만 적는다")
    ap.add_argument("--check-against", help="원본(report.md). 원본의 코드가 입력에 모두 남았는지 대조한다")
    ap.add_argument("--strict-coverage", action="store_true", help="원본에만 있는 코드가 있으면 실패(종료 코드 1)")
    ap.add_argument("--force", action="store_true", help="출력 파일이 있으면 덮어쓰기")
    args = ap.parse_args()

    lines = read_lines(args.input)
    try:
        ledger = read_ledger(args.citations)
    except SpecError as exc:
        sys.stderr.write("[오류] {}\n".format(exc))
        sys.exit(1)

    if args.check:
        codes = document_codes(lines)
        missing = [c for c in codes if c not in ledger]
        unused = sorted((c for c in ledger if c not in codes), key=sort_key)
        print("본문 코드 {}개 / 대장 {}개".format(len(codes), len(ledger)))
        if unused:
            print("본문에 쓰이지 않은 대장 항목 {}개: {}".format(len(unused), ", ".join(unused)))
        if missing:
            sys.stderr.write("[오류] 대장에 없는 코드 {}개: {}\n".format(len(missing), ", ".join(missing)))
            sys.exit(1)
        print("대장 점검 통과")
        return

    if not args.output:
        sys.stderr.write("-o <각주 원고 경로>가 필요합니다 (점검만 하려면 --check).\n")
        sys.exit(2)
    dst = Path(args.output)
    if dst.resolve() == Path(args.input).resolve():
        sys.stderr.write("입력 파일과 같은 경로에는 쓰지 않습니다.\n")
        sys.exit(2)
    if dst.exists() and not args.force:
        sys.stderr.write("출력 파일이 이미 있습니다: {} (덮어쓰려면 --force)\n".format(dst))
        sys.exit(2)

    conv = Converter(ledger, mode=args.mode, style=args.style, external=args.external)
    if args.mode == "endnote":
        conv.assign_numbers(document_codes(lines))
    out = conv.convert(lines)
    if conv.missing:
        sys.stderr.write(
            "[오류] 대장에 없는 코드 {}개: {}\n각주 원고를 만들지 않았습니다. sources/citations.md에 추가한 뒤 다시 실행하세요.\n".format(
                len(conv.missing), ", ".join(conv.missing)
            )
        )
        sys.exit(1)

    only_in_source = []
    if args.check_against:
        present = set(document_codes(lines))
        only_in_source = [c for c in document_codes(read_lines(args.check_against)) if c not in present]
        if only_in_source and args.strict_coverage:
            sys.stderr.write(
                "[오류] 원본에는 있는데 입력에 없는 코드 {}개: {}\n각주 원고를 만들지 않았습니다.\n".format(
                    len(only_in_source), ", ".join(only_in_source)
                )
            )
            sys.exit(1)

    leftover = document_codes(out) if args.mode != "footnote" else []
    if leftover:
        sys.stderr.write(
            "[오류] 출력에 근거 코드가 남았습니다: {}\n각주 원고를 만들지 않았습니다.\n".format(", ".join(leftover))
        )
        sys.exit(1)
    for line_no, text in conv.suspects:
        sys.stderr.write(
            "[경고] {}행: 근거 코드가 문장 속 명사처럼 쓰였습니다. 출처 이름을 쓰고 코드는 그 뒤에 붙이세요 — '{}'\n".format(
                line_no, text[:60])
        )

    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    except OSError as exc:
        sys.stderr.write("각주 원고 저장 실패: {}\n".format(exc))
        sys.exit(2)

    used = unique(conv.used)
    print("저장: {}".format(dst))
    if args.mode == "summary":
        print("각주 없음(요약) — 주요 출처 {}개".format(len(used)))
    elif args.mode == "endnote":
        print("출처 번호 {}개 / 본문 번호 표시 {}개 / 표 아래 자료 줄 {}개 / 쓰인 코드 {}개 / 없앤 근거 칸 {}개 / "
              "남은 코드 0개 / 명사 자리 경고 {}건".format(
                  len(set(conv.numbers.values())), len(conv.notes), conv.table_notes, len(used),
                  conv.dropped_columns, len(conv.suspects)))
    else:
        print("각주 {}개 / 표 아래 자료 줄 {}개 / 쓰인 코드 {}개 / 없앤 근거 칸 {}개".format(
            len(conv.notes), conv.table_notes, len(used), conv.dropped_columns))
    if args.check_against:
        if only_in_source:
            print("원본에만 있는 코드 {}개: {}".format(len(only_in_source), ", ".join(only_in_source)))
        else:
            print("원본의 코드가 모두 들어 있음")


if __name__ == "__main__":
    main()
