#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PDF 변환 스크립트(pdf_to_md.py) 시험.

줄 걷어내기·표 변환은 라이브러리 없이 시험한다. 실제 PDF 변환은 pdfplumber와
시험용 PDF를 만드는 pymupdf가 둘 다 있을 때만 시험한다.
"""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "ingest" / "scripts" / "pdf_to_md.py"

_spec = importlib.util.spec_from_file_location("pdf_to_md", SCRIPT)
pdf_to_md = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pdf_to_md)

try:
    import pdfplumber  # noqa: F401
    import pymupdf
except ImportError:  # pragma: no cover
    pymupdf = None


def line(text, edge=False, size=10.0):
    return {"kind": "line", "top": 0.0, "text": text, "size": size, "edge": edge}


class RepeatedLineTest(unittest.TestCase):
    def test_header_repeated_on_two_pages_is_removed(self):
        pages = [
            [line("2026 연수 자료집", edge=True), line("본문 가")],
            [line("2026 연수 자료집", edge=True), line("본문 나")],
        ]
        removed, _ = pdf_to_md.strip_repeated(pages)
        self.assertEqual(removed, 2)
        self.assertEqual([it["text"] for it in pages[0]], ["본문 가"])

    def test_line_that_appears_once_stays(self):
        pages = [[line("한 번만 나오는 머리말", edge=True), line("본문")], [line("본문 2")]]
        removed, _ = pdf_to_md.strip_repeated(pages)
        self.assertEqual(removed, 0)
        self.assertEqual(len(pages[0]), 2)

    def test_same_text_in_body_is_not_removed(self):
        pages = [[line("되풀이 문구")], [line("되풀이 문구")]]
        removed, _ = pdf_to_md.strip_repeated(pages)
        self.assertEqual(removed, 0)

    def test_page_number_lines_removed_only_at_edge(self):
        pages = [
            [line("- 1 -", edge=True), line("2024")],
            [line("Page 2 of 9", edge=True), line("본문")],
        ]
        removed, _ = pdf_to_md.strip_repeated(pages)
        self.assertEqual(removed, 2)
        self.assertEqual([it["text"] for it in pages[0]], ["2024"])

    def test_restriction_notice_kept_once(self):
        pages = [[line("무단 배포 금지", edge=True), line("가")],
                 [line("무단 배포 금지", edge=True), line("나")],
                 [line("무단 배포 금지", edge=True), line("다")]]
        removed, notices = pdf_to_md.strip_repeated(pages)
        self.assertEqual(removed, 2)
        self.assertEqual(notices, [(1, "무단 배포 금지")])
        self.assertEqual([it["text"] for it in pages[0]], ["무단 배포 금지", "가"])
        self.assertEqual([it["text"] for it in pages[1]], ["나"])

    def test_keep_repeated_option(self):
        pages = [[line("머리말", edge=True)], [line("머리말", edge=True)]]
        removed, _ = pdf_to_md.strip_repeated(pages, keep_repeated=True)
        self.assertEqual(removed, 0)


class TableTest(unittest.TestCase):
    def test_table_to_markdown(self):
        rows = pdf_to_md.table_to_md([["구분", "내용"], ["가", "첫 줄\n둘째 줄"], ["나|다", None]])
        self.assertEqual(rows[0], "| 구분 | 내용 |")
        self.assertEqual(rows[1], "|---|---|")
        self.assertEqual(rows[2], "| 가 | 첫 줄<br>둘째 줄 |")
        self.assertEqual(rows[3], "| 나\\|다 |  |")

    def test_single_column_or_row_is_not_a_table(self):
        self.assertIsNone(pdf_to_md.table_to_md([["상자 안 글"]]))
        self.assertIsNone(pdf_to_md.table_to_md([["가", "나"]]))
        self.assertIsNone(pdf_to_md.table_to_md([[None, None], ["", ""]]))


class RenderTest(unittest.TestCase):
    def test_page_markers_and_heading(self):
        pages = [[line("큰 제목", size=16.0), line("본문 문장")], []]
        out = pdf_to_md.render(pages, body_size=10.0)
        self.assertEqual(out[0], "<!-- p.1 -->")
        self.assertIn("## 큰 제목", out)
        self.assertIn("<!-- p.2 -->", out)

    def test_page_ranges(self):
        self.assertEqual(pdf_to_md.page_ranges([1, 2, 3, 7, 9, 10]), "1~3, 7, 9~10")


@unittest.skipIf(pymupdf is None, "pdfplumber 또는 pymupdf 없음")
class RealPdfTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="kdis 변환 ")
        self.root = Path(self._tmp.name)
        self.pdf = self.root / "연수 자료.pdf"
        doc = pymupdf.open()
        for n in (1, 2, 3):
            page = doc.new_page(width=595, height=842)
            page.insert_text((60, 40), "Training Handbook 2026", fontsize=9)
            page.insert_text((60, 120), "Chapter {} Overview".format(n), fontsize=18)
            page.insert_text((60, 160), "Body sentence number {} stays here.".format(n), fontsize=10)
            page.insert_text((60, 180), "Second body sentence on page {}.".format(n), fontsize=10)
            page.insert_text((60, 200), "Third body sentence on page {}.".format(n), fontsize=10)
            page.insert_text((280, 815), "- {} -".format(n), fontsize=9)
            if n == 2:
                x0, y0, cw, rh = 60, 300, 150, 24
                cells = [["School", "Year", "Target"], ["Alpha", "2024", "Graduate"], ["Beta", "2025", "All"]]
                for r in range(4):
                    page.draw_line((x0, y0 + r * rh), (x0 + 3 * cw, y0 + r * rh))
                for c in range(4):
                    page.draw_line((x0 + c * cw, y0), (x0 + c * cw, y0 + 3 * rh))
                for r, row in enumerate(cells):
                    for c, value in enumerate(row):
                        page.insert_text((x0 + c * cw + 6, y0 + r * rh + 16), value, fontsize=10)
        doc.save(str(self.pdf))
        doc.close()
        self.out = self.root / "out.md"

    def tearDown(self):
        self._tmp.cleanup()

    def run_script(self, *extra):
        return subprocess.run([sys.executable, str(SCRIPT), str(self.pdf), "-o", str(self.out), *extra],
                              capture_output=True)

    def test_convert(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        text = self.out.read_text(encoding="utf-8")
        for n in (1, 2, 3):
            self.assertIn("<!-- p.{} -->".format(n), text)
            self.assertIn("Body sentence number {} stays here.".format(n), text)
        self.assertNotIn("Training Handbook 2026", text)      # 되풀이 머리말
        self.assertNotIn("- 2 -", text)                         # 쪽 번호 줄
        self.assertIn("| School | Year | Target |", text)
        self.assertIn("| Beta | 2025 | All |", text)
        self.assertEqual(text.count("Alpha"), 1)                # 표 안 글이 본문에 다시 나오지 않는다
        self.assertIn("## Chapter 2 Overview", text)
        summary = result.stdout.decode("utf-8", "replace")
        self.assertIn("표 1개 (p.2)", summary)
        self.assertNotIn("Body sentence", summary)              # 원문을 표준 출력에 내지 않는다

    def test_existing_output_needs_force(self):
        self.out.write_text("기존", encoding="utf-8")
        self.assertEqual(self.run_script().returncode, 2)
        self.assertEqual(self.run_script("--force").returncode, 0)


if __name__ == "__main__":
    unittest.main()
