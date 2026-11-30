#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIS Flow Harness — HWPX의 각주를 위첨자 출처 번호로 바꾸는 후처리기.

`kordoc generate`는 각주 원고의 `[^k]` 표시를 한글 각주(hp:footNote)로 조판한다.
출처 번호 미주 방식(cite_footnotes.py --mode endnote)에서는 그 각주의 내용이 출처 번호(`4,5,7`)다.
이 스크립트는 각주를 지우고 그 자리에 같은 번호를 위첨자로 넣는다. 위첨자 글자 모양은
원래 글자 모양을 복제해 hh:supscript를 더해 만든다. 번호는 문서 끝 「참고 자료」 목록 번호와 같다.

사용법
    python hwpx_source_numbers.py <report.hwpx> [-o <출력.hwpx>]
        -o가 없으면 입력 파일을 바꾼다(임시 파일에 쓴 뒤 교체).

종료 코드: 0 성공 / 1 규격 위반(내용이 출처 번호가 아닌 각주, 남은 각주) / 2 입출력 오류
"""
import sys

for _stream in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

import argparse
import os
import re
import zipfile
from pathlib import Path

HEADER = "Contents/header.xml"
SECTION_RE = re.compile(r"^Contents/section\d+\.xml$")
PREVIEW = "Preview/PrvText.txt"
NOTE_RUN_RE = re.compile(
    r'<hp:run charPrIDRef="(\d+)"><hp:ctrl><hp:footNote\b.*?</hp:footNote></hp:ctrl></hp:run>', re.S
)
TEXT_RE = re.compile(r"<hp:t>(.*?)</hp:t>", re.S)
TAG_RE = re.compile(r"<[^>]+>")
NUMBERS_RE = re.compile(r"\d+(?:,\d+)*")
CHARPR_RE = re.compile(r'<hh:charPr id="(\d+)".*?</hh:charPr>', re.S)
COUNT_RE = re.compile(r'(<hh:charProperties itemCnt=")(\d+)(")')
CODE_RE = re.compile(r"\[(?:INDEX:\s*)?(?:S-\d+|ISS-\d+|ARC-\d+|profile|constraints|glossary)[\],·\s]")
MARK_RE = re.compile(r"\[\^[^\]\s]+\]")


class SpecError(Exception):
    """규격 위반 (종료 코드 1)."""


class Header:
    """header.xml의 글자 모양 목록. 위첨자 글자 모양을 필요할 때 만들어 더한다."""

    def __init__(self, xml):
        self.xml = xml
        self.props = {m.group(1): m.group(0) for m in CHARPR_RE.finditer(xml)}
        if not self.props:
            raise SpecError("header.xml에서 글자 모양(hh:charPr)을 찾지 못했습니다.")
        self.next_id = max(int(k) for k in self.props) + 1
        self.sup = {}       # 원래 글자 모양 id → 위첨자 글자 모양 id
        self.added = []

    def superscript_of(self, char_id):
        if char_id in self.sup:
            return self.sup[char_id]
        base = self.props.get(char_id)
        if base is None:
            raise SpecError("각주가 가리키는 글자 모양 {}이 header.xml에 없습니다.".format(char_id))
        if "<hh:supscript" in base:
            self.sup[char_id] = char_id
            return char_id
        new_id = str(self.next_id)
        self.next_id += 1
        clone = base.replace('<hh:charPr id="{}"'.format(char_id), '<hh:charPr id="{}"'.format(new_id), 1)
        clone = re.sub(r"<hh:subscript\s*/>", "", clone)
        clone = clone.replace("</hh:charPr>", "<hh:supscript/></hh:charPr>")
        self.added.append(clone)
        self.sup[char_id] = new_id
        return new_id

    def result(self):
        if not self.added:
            return self.xml
        end = self.xml.index("</hh:charProperties>")
        xml = self.xml[:end] + "".join(self.added) + self.xml[end:]
        total = len(self.props) + len(self.added)
        xml, n = COUNT_RE.subn(lambda m: m.group(1) + str(total) + m.group(3), xml, count=1)
        if n != 1:
            raise SpecError("header.xml의 글자 모양 개수(itemCnt)를 고치지 못했습니다.")
        return xml


def convert_section(xml, header):
    """각주 런을 위첨자 번호 런으로 바꾼다. (바꾼 XML, 바꾼 개수)를 돌려준다."""
    count = 0

    def swap(m):
        nonlocal count
        text = "".join(TAG_RE.sub("", t) for t in TEXT_RE.findall(m.group(0)))
        numbers = re.sub(r"\s+", "", text)
        if not NUMBERS_RE.fullmatch(numbers):
            raise SpecError("각주 내용이 출처 번호가 아닙니다 — '{}'".format(text.strip()[:40]))
        count += 1
        return '<hp:run charPrIDRef="{}"><hp:t>{}</hp:t></hp:run>'.format(header.superscript_of(m.group(1)), numbers)

    return NOTE_RUN_RE.sub(swap, xml), count


def main():
    ap = argparse.ArgumentParser(description="HWPX 각주 → 위첨자 출처 번호")
    ap.add_argument("input", help="kordoc generate로 만든 report.hwpx")
    ap.add_argument("-o", "--output", help="출력 경로 (생략하면 입력 파일을 바꾼다)")
    args = ap.parse_args()

    src = Path(args.input)
    dst = Path(args.output) if args.output else src
    tmp = dst.with_name(dst.name + ".tmp")
    try:
        with zipfile.ZipFile(src) as zin:
            infos = zin.infolist()
            data = {i.filename: zin.read(i.filename) for i in infos}
    except (OSError, zipfile.BadZipFile) as exc:
        sys.stderr.write("HWPX를 읽지 못했습니다: {}\n".format(exc))
        sys.exit(2)

    try:
        if HEADER not in data:
            raise SpecError("{}이 없습니다.".format(HEADER))
        header = Header(data[HEADER].decode("utf-8"))
        total, leftover_codes = 0, 0
        for name in data:
            if not SECTION_RE.match(name):
                continue
            xml, count = convert_section(data[name].decode("utf-8"), header)
            if re.search(r"<hp:footNote[\s>]", xml):  # 쪽 설정의 hp:footNotePr는 각주가 아니다
                raise SpecError("{}에 바꾸지 못한 각주가 남았습니다.".format(name))
            total += count
            leftover_codes += len(CODE_RE.findall(TAG_RE.sub("", xml)))
            data[name] = xml.encode("utf-8")
        data[HEADER] = header.result().encode("utf-8")
        if PREVIEW in data:  # 미리 보기 글에 남은 `[^k]` 표시를 지운다
            data[PREVIEW] = MARK_RE.sub("", data[PREVIEW].decode("utf-8")).encode("utf-8")
    except SpecError as exc:
        sys.stderr.write("[오류] {}\n파일을 바꾸지 않았습니다.\n".format(exc))
        sys.exit(1)

    try:
        with zipfile.ZipFile(tmp, "w") as zout:
            for info in infos:  # 원래 순서와 압축 방식 유지 (mimetype은 맨 앞, 무압축)
                zout.writestr(info, data[info.filename], compress_type=info.compress_type)
        os.replace(tmp, dst)
    except OSError as exc:
        sys.stderr.write("HWPX 저장 실패: {}\n".format(exc))
        try:
            tmp.unlink()
        except OSError:
            pass
        sys.exit(2)
    print("저장: {} (출처 번호 표시 {}개, 남은 각주 0개, 남은 근거 코드 {}개, 더한 위첨자 글자 모양 {}개)".format(
        dst, total, leftover_codes, len(header.added)))


if __name__ == "__main__":
    main()
