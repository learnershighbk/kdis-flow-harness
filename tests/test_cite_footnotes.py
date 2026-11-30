#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""각주 원고 변환기(cite_footnotes.py)와 워드 각주 조판(md_to_docx.py) 시험."""
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "draft" / "scripts" / "cite_footnotes.py"
DOCX_SCRIPT = ROOT / "skills" / "docx" / "scripts" / "md_to_docx.py"

try:
    import docx  # noqa: F401
except ImportError:  # pragma: no cover
    docx = None

LEDGER = """# 출처 대장

| 코드 | 짧은 이름 | 각주 문구 | 구분 |
|------|-----------|-----------|------|
| (예시) S-00 | 예시 | 예시 문구 | 외부 |
| S-01 | 가 대학(2024) | 가 대학, 「지침」(2024), https://example.org/a | 외부 |
| S-02 | 나 대학(2025) | 나 대학, "Policy" (2025), https://example.org/b | 외부 |
| S-09 | 현행 학사 규정 | 「학사 규정」 제8조 | 현행 규정 |
| ISS-001 | 내부 검토안 | 「내부 검토안」(2026) | 내부 |
| profile | 기관 프로필 | 기관 프로필(context/profile.md) | 내부 |
"""

REPORT = """# 시험 보고서

- 근거 표기: [S-nn] 외부 출처 · [ISS-nn] 내부 문서

## 현황
□ 평가 지침 정비 필요 [profile]
ㅇ 가 대학은 2024년에 개정함 [S-01].
ㅇ 두 대학이 같은 방향임 [S-01][S-02]
ㅇ 내부 문서도 같음 [INDEX: ISS-001]
ㅇ 가 대학 재확인 [S-01]

| 기관 | 연도 | 근거 |
|------|------|------|
| 가 대학 | 2024 | [S-01] |
| 나 대학 | 2025 [S-02] | [S-02] |

```
코드 블록 안의 [S-01]은 그대로
```
□ 현행 조문 [S-09], `[S-02]`는 표기 설명
"""


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="kdis 각주 ")
        self.root = Path(self._tmp.name)
        self.ledger = self.root / "citations.md"
        self.ledger.write_text(LEDGER, encoding="utf-8")
        self.src = self.root / "report.md"
        self.src.write_text(REPORT, encoding="utf-8")
        self.out = self.root / "report.fn.md"

    def tearDown(self):
        self._tmp.cleanup()

    def run_script(self, *extra, src=None):
        args = [sys.executable, str(SCRIPT), str(src or self.src), "--citations", str(self.ledger)]
        result = subprocess.run(args + list(extra), capture_output=True)
        return result.returncode, result.stdout.decode("utf-8", "replace"), result.stderr.decode("utf-8", "replace")

    def convert(self, *extra):
        code, out, err = self.run_script("-o", str(self.out), *extra)
        self.assertEqual(code, 0, err)
        return self.out.read_text(encoding="utf-8"), out


class FootnoteTest(Base):
    def test_codes_become_numbered_footnotes(self):
        text, summary = self.convert()
        self.assertIn("□ 평가 지침 정비 필요[^1]", text)
        self.assertIn("개정함[^2].", text)
        self.assertIn("같은 방향임[^3]", text)          # 붙어 있는 코드는 각주 하나
        self.assertIn("[^1]: 기관 프로필(context/profile.md) [profile]", text)
        self.assertIn("[^3]: 가 대학, 「지침」(2024), https://example.org/a [S-01]; 나 대학", text)
        self.assertIn("[^4]: 「내부 검토안」(2026) [ISS-001]", text)   # 예전 표기 [INDEX: …]
        self.assertIn("[^5]: 앞의 각주 2 참조 [S-01]", text)           # 같은 묶음이 다시 나옴
        self.assertIn("각주 6개", summary)

    def test_table_cells_get_source_line_instead_of_footnotes(self):
        text, summary = self.convert()
        self.assertIn("| 기관 | 연도 |\n", text)                      # 코드만 있던 근거 칸은 없앰
        self.assertIn("| 나 대학 | 2025 |", text)
        self.assertIn("※ 자료: 가 대학(2024) [S-01], 나 대학(2025) [S-02]", text)
        self.assertIn("표 아래 자료 줄 1개", summary)
        self.assertIn("없앤 근거 칸 1개", summary)

    def test_code_blocks_and_inline_code_are_untouched(self):
        text, _ = self.convert()
        self.assertIn("코드 블록 안의 [S-01]은 그대로", text)
        self.assertIn("`[S-02]`는 표기 설명", text)
        self.assertIn("[S-nn] 외부 출처", text)

    def test_reference_list_grouped_by_kind(self):
        text, _ = self.convert("--style", "gaejosik")
        tail = text[text.index("## 참고 자료"):]
        self.assertLess(tail.index("□ 외부 자료"), tail.index("□ 현행 규정"))
        self.assertLess(tail.index("□ 현행 규정"), tail.index("□ 내부 자료"))
        self.assertIn("  ㅇ 「학사 규정」 제8조 [S-09]", tail)

    def test_summary_mode_has_no_footnotes(self):
        text, _ = self.convert("--mode", "summary")
        self.assertNotIn("[^", text)
        self.assertNotIn("참고 자료", text)
        self.assertNotIn("※ 자료:", text)
        self.assertIn("※ 주요 출처: 기관 프로필, 가 대학(2024), 나 대학(2025), 내부 검토안, 현행 학사 규정", text)

    def test_external_hides_internal_names(self):
        text, _ = self.convert("--external")
        self.assertNotIn("내부 검토안", text)
        self.assertNotIn("ISS-001", text)
        self.assertNotIn("기관 프로필", text)
        self.assertIn("[^1]: 내부 자료", text)
        self.assertIn("내부 자료 2건", text)
        self.assertIn("「학사 규정」 제8조 [S-09]", text)               # 현행 규정은 그대로

    def test_input_file_is_not_modified(self):
        self.convert()
        self.assertEqual(self.src.read_text(encoding="utf-8"), REPORT)


class LedgerCheckTest(Base):
    def test_missing_code_fails_and_writes_nothing(self):
        self.src.write_text(REPORT + "\nㅇ 대장에 없는 출처 [S-77]\n", encoding="utf-8")
        code, _, err = self.run_script("-o", str(self.out))
        self.assertEqual(code, 1)
        self.assertIn("S-77", err)
        self.assertFalse(self.out.exists())

    def test_check_mode(self):
        code, out, _ = self.run_script("--check")
        self.assertEqual(code, 0)
        self.assertIn("대장 점검 통과", out)
        self.src.write_text("본문 [ARC-003]\n", encoding="utf-8")
        code, _, err = self.run_script("--check")
        self.assertEqual(code, 1)
        self.assertIn("ARC-003", err)

    def test_bad_ledger_kind_is_rejected(self):
        self.ledger.write_text(LEDGER.replace("| 현행 규정 |", "| 규정 |"), encoding="utf-8")
        code, _, err = self.run_script("-o", str(self.out))
        self.assertEqual(code, 1)
        self.assertIn("구분", err)

    def test_coverage_against_original(self):
        short = self.root / "report.hwpx.md"
        short.write_text("# 요약\n□ 가 대학은 개정함 [S-01]\n", encoding="utf-8")
        code, out, _ = self.run_script("-o", str(self.out), "--check-against", str(self.src), src=short)
        self.assertEqual(code, 0)
        self.assertIn("원본에만 있는 코드 4개", out)
        code, _, err = self.run_script("-o", str(self.out), "--force", "--check-against", str(self.src),
                                       "--strict-coverage", src=short)
        self.assertEqual(code, 1)
        self.assertIn("S-02", err)

    def test_existing_output_needs_force(self):
        self.out.write_text("기존", encoding="utf-8")
        code, _, _ = self.run_script("-o", str(self.out))
        self.assertEqual(code, 2)


@unittest.skipIf(docx is None, "python-docx 없음")
class DocxFootnoteTest(Base):
    def make_docx(self, markdown):
        src = self.root / "report.docx.fn.md"
        src.write_text(markdown, encoding="utf-8")
        dst = self.root / "report.docx"
        result = subprocess.run([sys.executable, str(DOCX_SCRIPT), str(src), str(dst), "--force"], capture_output=True)
        return result, dst

    def test_footnotes_are_written_as_word_footnotes(self):
        text, _ = self.convert("--style", "gaejosik")
        result, dst = self.make_docx(text)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        self.assertIn("각주 6개", result.stdout.decode("utf-8", "replace"))
        with zipfile.ZipFile(dst) as z:
            names = z.namelist()
            self.assertIn("word/footnotes.xml", names)
            notes = z.read("word/footnotes.xml").decode("utf-8")
            body = z.read("word/document.xml").decode("utf-8")
            rels = z.read("word/_rels/document.xml.rels").decode("utf-8")
            types = z.read("[Content_Types].xml").decode("utf-8")
        self.assertEqual(body.count("<w:footnoteReference "), 6)
        self.assertEqual(notes.count("<w:footnoteRef/>"), 6)
        self.assertIn("앞의 각주 2 참조", notes)
        self.assertNotIn("[^", body)
        self.assertIn("footnotes.xml", rels)
        self.assertIn("footnotes+xml", types)
        docx.Document(str(dst))                                        # 다시 열리는지

    def test_undefined_footnote_is_an_error(self):
        result, dst = self.make_docx("# 제목\n□ 내용[^9]\n")
        self.assertEqual(result.returncode, 1)
        self.assertFalse(dst.exists())

    def test_document_without_footnotes_has_no_footnote_part(self):
        result, dst = self.make_docx("# 제목\n□ 내용\n")
        self.assertEqual(result.returncode, 0)
        with zipfile.ZipFile(dst) as z:
            self.assertNotIn("word/footnotes.xml", z.namelist())


if __name__ == "__main__":
    unittest.main()
