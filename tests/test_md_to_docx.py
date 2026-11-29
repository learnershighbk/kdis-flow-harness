#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""워드 변환 스크립트(md_to_docx.py) 표 처리 시험. python-docx가 없으면 건너뛴다."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "docx" / "scripts" / "md_to_docx.py"

try:
    import docx  # noqa: F401
except ImportError:  # pragma: no cover
    docx = None

SAMPLE = """# 표 변환 시험

| 구분 | 내용 | 비고 |
|------|------|------|
| 가 대학 | 1년 과정<br>온라인 병행<br/>야간 운영 | 2024년 |
| 나 대학 | 선택 A \\| 선택 B | 확인 <BR /> 필요 |
| 다 대학 | 일반 칸 | |
"""


@unittest.skipIf(docx is None, "python-docx 없음")
class TableTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="kdis 변환 ")
        root = Path(self._tmp.name)
        src = root / "report.docx.md"
        src.write_text(SAMPLE, encoding="utf-8")
        self.out = root / "report.docx"
        result = subprocess.run([sys.executable, str(SCRIPT), str(src), str(self.out)], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        self.table = docx.Document(str(self.out)).tables[0]

    def tearDown(self):
        self._tmp.cleanup()

    def cell_lines(self, r, c):
        return [p.text for p in self.table.rows[r].cells[c].paragraphs]

    def test_br_becomes_line_break(self):
        self.assertEqual(self.cell_lines(1, 1), ["1년 과정", "온라인 병행", "야간 운영"])
        self.assertEqual(self.cell_lines(2, 2), ["확인", "필요"])

    def test_escaped_pipe_stays_in_cell(self):
        self.assertEqual(len(self.table.columns), 3)
        self.assertEqual(self.cell_lines(2, 1), ["선택 A | 선택 B"])
        self.assertEqual(self.cell_lines(3, 2), [""])

    def test_cell_margins(self):
        self.assertIn("tblCellMar", self.table._tbl.tblPr.xml)


if __name__ == "__main__":
    unittest.main()
