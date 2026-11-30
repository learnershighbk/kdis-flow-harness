#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIS Flow Harness — 개조식 마크다운(report.docx.md) → 세로 A4 DOCX 변환기.

입력 문법 (docx 스킬이 report.md를 이 형식으로 재구성한 뒤 호출한다)
  # 제목                  문서 제목 (가운데, 굵게)
  > 작성 정보              제목 바로 아래 오른쪽 정렬 줄 (부서·일자 등)
  ## I. 대제목             장 제목
  ### 1. 중제목            절 제목
  □ ...                    1수준
  ㅇ ... (또는 ○)          2수준
  - ...                    3수준
  · ... (또는 ∙)           4수준
  ※ ...                    주석 (바로 앞 항목 수준에 맞춰 들여쓰기, 작은 글씨)
  | a | b |                표 (첫 줄 머리글, 둘째 줄 구분선) — 최대 5열
  <!-- pagebreak -->       쪽 나눔
  **굵게**                  문장 안 굵게
  글[^1]                   각주 표시 — 워드 각주로 조판 (번호는 워드가 나온 순서대로 매긴다)
  [^1]: 각주 문구           각주 내용 (한 줄, 보통 문서 끝). 문구 끝의 근거 코드 [S-01]은 작은 회색 글씨
  그 밖의 줄               일반 문단

종료 코드: 0 성공 / 1 입력 규격 위반(표 열 초과 등) / 2 python-docx 없음·입출력 오류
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
from xml.sax.saxutils import escape as xml_escape

try:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
    from docx.opc.constants import CONTENT_TYPE as CT
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.opc.packuri import PackURI
    from docx.opc.part import Part
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor
except ImportError:
    sys.stderr.write(
        "python-docx가 설치되어 있지 않습니다. 사용자 승인 후 설치하세요:\n"
        "  python -m pip install python-docx\n"
    )
    sys.exit(2)

MAX_COLS = 5
PAGE_WIDTH_CM = 21.0
MARGIN_CM = {"top": 2.0, "bottom": 1.5, "left": 2.0, "right": 2.0}

# 수준: (기호, 왼쪽 들여쓰기 cm, 글자 크기 pt, 위 간격 pt)
LEVELS = {
    1: ("□", 0.0, 12.5, 8),
    2: ("ㅇ", 0.6, 12.0, 3),
    3: ("-", 1.2, 11.5, 1),
    4: ("·", 1.8, 11.0, 0),
}
BULLET_RE = re.compile(r"^\s*(□|ㅇ|○|-|·|∙)\s+(.*)$")
BULLET_LEVEL = {"□": 1, "ㅇ": 2, "○": 2, "-": 3, "·": 4, "∙": 4}
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
BR_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
CELL_SPLIT_RE = re.compile(r"(?<!\\)\|")
CELL_MARGIN_TWIPS = {"top": 57, "bottom": 57, "left": 113, "right": 113}  # 0.1cm / 0.2cm
HANG_CM = 0.55
FN_REF_RE = re.compile(r"\[\^([^\]\s]+)\]")
FN_DEF_RE = re.compile(r"^\[\^([^\]\s]+)\]:\s*(.*)$")
FN_CODE_RE = re.compile(r"(\[(?:S-\d+|ISS-\d+|ARC-\d+|profile|constraints|glossary)\])")
FN_SIZE_PT = 9
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def set_run_font(run, font, size=None, bold=None, color=None):
    run.font.name = font
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), font)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color


class Footnotes:
    """각주 모음. 본문에 각주 표시를 넣고, 저장할 때 word/footnotes.xml을 만든다."""

    def __init__(self, font):
        self.font = font
        self.definitions = {}   # 표시 이름 → 각주 문구
        self.items = []         # 본문에 나온 순서대로의 각주 문구
        self.undefined = []
        self.referenced = set()

    def add_reference(self, paragraph, label):
        """본문 문단에 각주 표시를 넣는다. 정의가 없으면 False."""
        if label not in self.definitions:
            if label not in self.undefined:
                self.undefined.append(label)
            return False
        self.referenced.add(label)
        self.items.append(self.definitions[label])
        run = paragraph.add_run()
        rpr = run._element.get_or_add_rPr()
        vert = OxmlElement("w:vertAlign")
        vert.set(qn("w:val"), "superscript")
        rpr.append(vert)
        ref = OxmlElement("w:footnoteReference")
        ref.set(qn("w:id"), str(len(self.items)))
        run._element.append(ref)
        return True

    def _rpr(self, half_points, extra=""):
        font = xml_escape(self.font, {'"': "&quot;"})
        return (
            '<w:rPr><w:rFonts w:ascii="{0}" w:hAnsi="{0}" w:eastAsia="{0}" w:cs="{0}"/>{1}'
            '<w:sz w:val="{2}"/><w:szCs w:val="{2}"/></w:rPr>'
        ).format(font, extra, half_points)

    def _text_runs(self, text):
        runs = []
        for k, piece in enumerate(FN_CODE_RE.split(text)):
            if not piece:
                continue
            if k % 2 == 1:  # 근거 코드: 작은 회색 글씨 (추적용)
                rpr = self._rpr((FN_SIZE_PT - 2) * 2, '<w:color w:val="7F7F7F"/>')
            else:
                rpr = self._rpr(FN_SIZE_PT * 2)
            runs.append('<w:r>{}<w:t xml:space="preserve">{}</w:t></w:r>'.format(rpr, xml_escape(piece)))
        return "".join(runs)

    def xml(self):
        ppr = '<w:pPr><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>'
        parts = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<w:footnotes xmlns:w="{}">'.format(W_NS),
            '<w:footnote w:type="separator" w:id="-1"><w:p>{}<w:r><w:separator/></w:r></w:p></w:footnote>'.format(ppr),
            '<w:footnote w:type="continuationSeparator" w:id="0"><w:p>{}<w:r><w:continuationSeparator/></w:r></w:p></w:footnote>'.format(ppr),
        ]
        for number, text in enumerate(self.items, 1):
            mark = self._rpr(FN_SIZE_PT * 2, '<w:vertAlign w:val="superscript"/>')
            parts.append(
                '<w:footnote w:id="{}"><w:p>{}<w:r>{}<w:footnoteRef/></w:r>'
                '<w:r>{}<w:t xml:space="preserve"> </w:t></w:r>{}</w:p></w:footnote>'.format(
                    number, ppr, mark, self._rpr(FN_SIZE_PT * 2), self._text_runs(text))
            )
        parts.append("</w:footnotes>")
        return "".join(parts).encode("utf-8")

    def attach(self, document):
        """각주가 있으면 문서 꾸러미에 각주 부분을 더한다."""
        if not self.items:
            return
        part = Part(PackURI("/word/footnotes.xml"), CT.WML_FOOTNOTES, self.xml(), document.part.package)
        document.part.relate_to(part, RT.FOOTNOTES)


_FOOTNOTES = None  # 변환 중인 문서의 각주 모음 (Converter가 정한다)


def _add_text(paragraph, text, font, size, bold):
    """각주 표시([^n])를 반영해 글자를 넣는다."""
    pos = 0
    for m in FN_REF_RE.finditer(text):
        if _FOOTNOTES is None:
            break
        if m.start() > pos:
            set_run_font(paragraph.add_run(text[pos:m.start()]), font, size, bold)
        if not _FOOTNOTES.add_reference(paragraph, m.group(1)):
            set_run_font(paragraph.add_run(m.group(0)), font, size, bold)
        pos = m.end()
    if pos < len(text):
        set_run_font(paragraph.add_run(text[pos:]), font, size, bold)


def add_inline(paragraph, text, font, size, bold=False):
    """**굵게** 표기와 각주 표시를 반영해 문단에 글자를 넣는다."""
    pos = 0
    for m in BOLD_RE.finditer(text):
        if m.start() > pos:
            _add_text(paragraph, text[pos:m.start()], font, size, bold)
        _add_text(paragraph, m.group(1), font, size, True)
        pos = m.end()
    if pos < len(text):
        _add_text(paragraph, text[pos:], font, size, bold)


def para_format(p, left_cm=0.0, first_cm=0.0, before=0, after=0, line=1.3, align=None):
    pf = p.paragraph_format
    pf.left_indent = Cm(left_cm)
    pf.first_line_indent = Cm(first_cm)
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = line
    if align is not None:
        p.alignment = align


def shade_cell(cell, hex_fill):
    tcpr = cell._element.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    tcpr.append(shd)


def split_row(line):
    """표 행을 칸으로 나눈다. 칸 안의 `\\|`는 세로줄 문자로 남긴다."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip().replace("\\|", "|") for c in CELL_SPLIT_RE.split(s)]


def set_cell_margins(table):
    """표 전체 칸의 안쪽 여백을 정한다."""
    tblpr = table._tbl.tblPr
    mar = tblpr.find(qn("w:tblCellMar"))
    if mar is None:
        mar = OxmlElement("w:tblCellMar")
        tblpr.append(mar)
    for side, twips in CELL_MARGIN_TWIPS.items():
        el = OxmlElement("w:" + side)
        el.set(qn("w:w"), str(twips))
        el.set(qn("w:type"), "dxa")
        mar.append(el)


class Converter:
    def __init__(self, font):
        self.font = font
        self.doc = Document()
        self.errors = []
        self.warnings = []
        self.last_level = 0
        self.footnotes = Footnotes(font)
        self._setup()

    def _setup(self):
        sec = self.doc.sections[0]
        sec.orientation = WD_ORIENT.PORTRAIT
        sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
        sec.top_margin = Cm(MARGIN_CM["top"])
        sec.bottom_margin = Cm(MARGIN_CM["bottom"])
        sec.left_margin = Cm(MARGIN_CM["left"])
        sec.right_margin = Cm(MARGIN_CM["right"])
        normal = self.doc.styles["Normal"]
        normal.font.name = self.font
        normal.font.size = Pt(11)
        rpr = normal.element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.append(rfonts)
        rfonts.set(qn("w:eastAsia"), self.font)

    # --- 블록별 출력 ---
    def title(self, text):
        p = self.doc.add_paragraph()
        para_format(p, after=4, align=WD_ALIGN_PARAGRAPH.CENTER)
        add_inline(p, text, self.font, 16, bold=True)

    def meta(self, text):
        p = self.doc.add_paragraph()
        para_format(p, after=2, align=WD_ALIGN_PARAGRAPH.RIGHT)
        add_inline(p, text, self.font, 10)

    def heading(self, text, level):
        p = self.doc.add_paragraph()
        size = 14 if level == 2 else 12.5
        para_format(p, before=14 if level == 2 else 10, after=4)
        p.paragraph_format.keep_with_next = True
        add_inline(p, text, self.font, size, bold=True)
        self.last_level = 0

    def bullet(self, symbol, text, line_no):
        level = BULLET_LEVEL[symbol]
        if level > self.last_level + 1:
            self.warnings.append(
                "{}행: 위계 건너뜀 ({}수준 다음에 {}수준) — '{}'".format(
                    line_no, self.last_level or "제목", level, text[:20]
                )
            )
        sym, left, size, before = LEVELS[level]
        p = self.doc.add_paragraph()
        para_format(p, left_cm=left + HANG_CM, first_cm=-HANG_CM, before=before, after=1)
        set_run_font(p.add_run(sym + " "), self.font, size, bold=(level == 1))
        add_inline(p, text, self.font, size, bold=False)
        self.last_level = level

    def note(self, text):
        left = LEVELS.get(self.last_level, LEVELS[1])[1] + HANG_CM
        p = self.doc.add_paragraph()
        para_format(p, left_cm=left + HANG_CM, first_cm=-HANG_CM, after=1)
        add_inline(p, "※ " + text, self.font, 10)

    def plain(self, text):
        p = self.doc.add_paragraph()
        para_format(p, after=2)
        add_inline(p, text, self.font, 11)

    def table(self, rows, line_no):
        header, body = rows[0], rows[1:]
        ncols = len(header)
        if ncols > MAX_COLS:
            self.errors.append(
                "{}행: 표 열이 {}개입니다 (최대 {}열). 표를 나누거나 행·열을 바꿔 재구성하세요.".format(
                    line_no, ncols, MAX_COLS
                )
            )
            return
        table = self.doc.add_table(rows=1 + len(body), cols=ncols)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        set_cell_margins(table)
        usable = PAGE_WIDTH_CM - MARGIN_CM["left"] - MARGIN_CM["right"]
        width = Cm(usable / ncols)
        for r_idx, row in enumerate([header] + body):
            cells = (row + [""] * ncols)[:ncols]
            if len(row) > ncols:
                self.warnings.append("{}행 근처: 머리글보다 칸이 많은 표 행 — 넘친 칸은 버림".format(line_no))
            for c_idx, value in enumerate(cells):
                cell = table.rows[r_idx].cells[c_idx]
                cell.width = width
                # 칸 안의 <br>은 줄바꿈: 줄마다 문단 하나
                for k, piece in enumerate(BR_RE.split(value)):
                    p = cell.paragraphs[0] if k == 0 else cell.add_paragraph()
                    para_format(p, line=1.15,
                                align=WD_ALIGN_PARAGRAPH.CENTER if r_idx == 0 else None)
                    add_inline(p, piece.strip(), self.font, 10, bold=(r_idx == 0))
                if r_idx == 0:
                    shade_cell(cell, "D9D9D9")
        if table.rows:
            hdr = table.rows[0]._tr
            trpr = hdr.get_or_add_trPr()
            tbl_header = OxmlElement("w:tblHeader")
            tbl_header.set(qn("w:val"), "true")
            trpr.append(tbl_header)
        spacer = self.doc.add_paragraph()
        para_format(spacer, after=2)

    def page_break(self):
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    # --- 파싱 ---
    def convert(self, lines):
        global _FOOTNOTES
        _FOOTNOTES = self.footnotes
        body = []
        for raw in lines:
            m = FN_DEF_RE.match(raw.strip())
            if m:
                if m.group(1) in self.footnotes.definitions:
                    self.errors.append("각주 [^{}]가 두 번 정의되었습니다.".format(m.group(1)))
                self.footnotes.definitions[m.group(1)] = m.group(2).strip()
            else:
                body.append(raw)
        try:
            self._convert_body(body)
        finally:
            _FOOTNOTES = None
        for label in self.footnotes.undefined:
            self.errors.append("각주 [^{0}]의 내용(`[^{0}]: ...` 줄)이 없습니다.".format(label))
        unused = [k for k in self.footnotes.definitions if k not in self.footnotes.referenced]
        if unused:
            self.warnings.append("본문에서 쓰이지 않은 각주 {}개: {}".format(
                len(unused), ", ".join("[^{}]".format(k) for k in unused[:10])))

    def _convert_body(self, lines):
        i = 0
        seen_title = False
        after_title = False
        while i < len(lines):
            raw = lines[i].rstrip("\n")
            line = raw.strip()
            no = i + 1
            if not line:
                i += 1
                continue
            if line == "<!-- pagebreak -->":
                self.page_break()
                i += 1
                continue
            if line.startswith("<!--"):
                i += 1
                continue
            if line.startswith("|") and i + 1 < len(lines) and TABLE_SEP_RE.match(lines[i + 1]):
                rows = [split_row(line)]
                i += 2
                while i < len(lines) and lines[i].strip().startswith("|"):
                    rows.append(split_row(lines[i]))
                    i += 1
                self.table(rows, no)
                after_title = False
                continue
            if line.startswith("# ") and not seen_title:
                self.title(line[2:].strip())
                seen_title = after_title = True
            elif line.startswith("> ") and after_title:
                self.meta(line[2:].strip())
            elif line.startswith("## "):
                self.heading(line[3:].strip(), 2)
                after_title = False
            elif line.startswith("### "):
                self.heading(line[4:].strip(), 3)
                after_title = False
            elif line.startswith("#"):
                self.warnings.append("{}행: 지원하지 않는 제목 수준 — 일반 문단으로 처리".format(no))
                self.plain(line.lstrip("#").strip())
                after_title = False
            elif line.startswith("※"):
                self.note(line[1:].strip())
                after_title = False
            else:
                m = BULLET_RE.match(raw)
                if m:
                    self.bullet(m.group(1), m.group(2).strip(), no)
                else:
                    self.plain(line)
                after_title = False
            i += 1


def main():
    ap = argparse.ArgumentParser(description="개조식 마크다운 → 세로 A4 DOCX")
    ap.add_argument("input", help="report.docx.md 경로")
    ap.add_argument("output", help="출력 .docx 경로")
    ap.add_argument("--font", default="맑은 고딕", help="본문 글꼴 (기본: 맑은 고딕)")
    ap.add_argument("--force", action="store_true", help="출력 파일이 있으면 덮어쓰기")
    args = ap.parse_args()

    src, dst = Path(args.input), Path(args.output)
    if dst.exists() and not args.force:
        sys.stderr.write("출력 파일이 이미 있습니다: {} (덮어쓰려면 --force)\n".format(dst))
        sys.exit(2)
    try:
        lines = src.read_text(encoding="utf-8-sig").splitlines()
    except OSError as exc:
        sys.stderr.write("입력 파일을 읽지 못했습니다: {}\n".format(exc))
        sys.exit(2)

    conv = Converter(args.font)
    conv.convert(lines)

    for w in conv.warnings:
        sys.stderr.write("[경고] " + w + "\n")
    if conv.errors:
        for e in conv.errors:
            sys.stderr.write("[오류] " + e + "\n")
        sys.stderr.write("규격 위반이 있어 DOCX를 만들지 않았습니다.\n")
        sys.exit(1)

    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        conv.footnotes.attach(conv.doc)
        conv.doc.save(str(dst))
    except OSError as exc:
        sys.stderr.write("DOCX 저장 실패: {}\n".format(exc))
        sys.exit(2)
    print("저장: {} (각주 {}개, 경고 {}건)".format(dst, len(conv.footnotes.items), len(conv.warnings)))


if __name__ == "__main__":
    main()
