#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""각주 원고 변환기(cite_footnotes.py)와 출처 번호 조판(md_to_docx.py, hwpx_source_numbers.py) 시험."""
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "draft" / "scripts" / "cite_footnotes.py"
DOCX_SCRIPT = ROOT / "skills" / "docx" / "scripts" / "md_to_docx.py"
HWPX_SCRIPT = ROOT / "skills" / "hwpx" / "scripts" / "hwpx_source_numbers.py"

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
        self.assertNotIn("근거 표기:", text)                      # 표기 안내 줄은 출력에서 뺀다

    def test_legend_line_codes_are_not_counted(self):
        self.src.write_text("# 제목\n- 근거 표기: [S-nn] 외부 출처 · [profile]·[constraints] 기관 기본 문서\n\n본문 [S-01]\n",
                            encoding="utf-8")
        code, out, err = self.run_script("--check")
        self.assertEqual(code, 0, err)                            # constraints는 대장에 없지만 안내 줄이라 세지 않는다
        self.assertIn("본문 코드 1개", out)
        text, _ = self.convert()
        self.assertNotIn("constraints", text)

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


class EndnoteTest(Base):
    """출처 번호 미주 (--mode endnote, docx·hwpx용)."""

    def test_numbers_are_fixed_per_source_in_reference_order(self):
        text, summary = self.convert("--mode", "endnote", "--style", "gaejosik")
        notes = dict(line[2:].split("]: ") for line in text.splitlines() if line.startswith("[^"))
        self.assertIn("□ 평가 지침 정비 필요[^1]", text)
        self.assertEqual(notes["1"], "5")                 # profile: 내부 자료의 마지막
        self.assertEqual(notes["2"], "1")                 # S-01
        self.assertEqual(notes["3"], "1,2")               # 붙어 있는 코드는 쉼표로 묶음
        self.assertEqual(notes["5"], "1")                 # 같은 출처는 다시 나와도 같은 번호
        self.assertNotIn("앞의 각주", text)
        tail = text[text.index("## 참고 자료"):]
        self.assertIn("※ 본문의 위첨자 번호는 아래 목록 번호와 같음", tail)
        for entry in ("  ㅇ [1] 가 대학, 「지침」(2024), https://example.org/a", "  ㅇ [3] 「학사 규정」 제8조",
                      "  ㅇ [4] 「내부 검토안」(2026)", "  ㅇ [5] 기관 프로필(context/profile.md)"):
            self.assertIn(entry, tail)
        self.assertIn("출처 번호 5개", summary)
        self.assertIn("남은 코드 0개", summary)

    def test_no_codes_remain_in_output(self):
        text, _ = self.convert("--mode", "endnote")
        kept = "코드 블록 안의 [S-01]은 그대로"
        self.assertIn(kept, text)
        rest = text.replace(kept, "").replace("`[S-02]`", "")
        for code in ("S-01", "S-02", "S-09", "ISS-001", "[profile]"):
            self.assertNotIn(code, rest)

    def test_table_source_line_uses_names_with_numbers(self):
        text, _ = self.convert("--mode", "endnote")
        self.assertIn("※ 자료: 가 대학(2024)[^6], 나 대학(2025)[^7]", text)
        self.assertIn("[^6]: 1", text)
        self.assertIn("[^7]: 2", text)

    def test_repeated_number_in_same_paragraph_is_omitted(self):
        self.src.write_text("ㅇ 가 대학 [S-01] 사례와 나 대학 [S-02][S-01] 사례, 다시 [S-01]\n", encoding="utf-8")
        text, _ = self.convert("--mode", "endnote")
        self.assertIn("ㅇ 가 대학[^1] 사례와 나 대학[^2] 사례, 다시\n", text)
        self.assertIn("[^2]: 2", text)
        self.assertNotIn("[^3]", text)

    def test_noun_use_of_code_is_warned(self):
        self.src.write_text("ㅇ 검토는 [ISS-001]\nㅇ 커리큘럼: [ISS-001]의 내용\nㅇ 정상 문장임 [S-01]\n", encoding="utf-8")
        code, out, err = self.run_script("-o", str(self.out), "--mode", "endnote")
        self.assertEqual(code, 0)
        self.assertIn("[경고] 1행", err)
        self.assertIn("[경고] 2행", err)
        self.assertNotIn("3행", err)
        self.assertIn("명사 자리 경고 2건", out)

    def test_external_shares_one_number_for_internal_sources(self):
        text, summary = self.convert("--mode", "endnote", "--external")
        self.assertNotIn("내부 검토안", text)
        self.assertNotIn("기관 프로필", text)
        self.assertIn("[4] 내부 자료 2건", text)
        self.assertIn("[^1]: 4", text)
        self.assertIn("출처 번호 4개", summary)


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
class DocxSourceNumberTest(Base):
    def make_docx(self, markdown):
        src = self.root / "report.docx.fn.md"
        src.write_text(markdown, encoding="utf-8")
        dst = self.root / "report.docx"
        result = subprocess.run([sys.executable, str(DOCX_SCRIPT), str(src), str(dst), "--force"], capture_output=True)
        return result, dst

    def test_markers_become_superscript_numbers_without_footnotes(self):
        self.src.write_text("# 제목\n□ 두 대학이 같은 방향임 [S-01][S-02]\nㅇ 현행 조문 [S-09]\n", encoding="utf-8")
        text, _ = self.convert("--mode", "endnote", "--style", "gaejosik")
        result, dst = self.make_docx(text)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        out = result.stdout.decode("utf-8", "replace")
        self.assertIn("출처 번호 표시 2개", out)
        self.assertIn("각주 0개", out)
        self.assertIn("남은 근거 코드 0개", out)
        with zipfile.ZipFile(dst) as z:
            self.assertNotIn("word/footnotes.xml", z.namelist())
            body = z.read("word/document.xml").decode("utf-8")
        self.assertNotIn("footnoteReference", body)
        self.assertNotIn("[^", body)
        document = docx.Document(str(dst))
        sup = [r.text for p in document.paragraphs for r in p.runs if r.font.superscript]
        self.assertEqual(sup, ["1,2", "3"])
        self.assertTrue(any(p.text.endswith("[3] 「학사 규정」 제8조") for p in document.paragraphs))

    def test_undefined_marker_is_an_error(self):
        result, dst = self.make_docx("# 제목\n□ 내용[^9]\n")
        self.assertEqual(result.returncode, 1)
        self.assertFalse(dst.exists())

    def test_leftover_codes_are_counted(self):
        result, _ = self.make_docx("# 제목\n□ 내용 [S-01][ISS-002]\n")
        self.assertEqual(result.returncode, 0)
        self.assertIn("남은 근거 코드 2개",result.stdout.decode("utf-8", "replace"))


HWPX_HEADER = (
    '<hh:head xmlns:hh="h"><hh:charProperties itemCnt="2">'
    '<hh:charPr id="0" height="1000"><hh:offset hangul="0"/></hh:charPr>'
    '<hh:charPr id="1" height="1200" bold="1"><hh:offset hangul="0"/></hh:charPr>'
    '</hh:charProperties></hh:head>'
)


def hwpx_note(char_id, number, text):
    return (
        '<hp:run charPrIDRef="{0}"><hp:ctrl><hp:footNote number="{1}" suffixChar="41" instId="{1}">'
        '<hp:subList id=""><hp:p paraPrIDRef="0"><hp:run charPrIDRef="{0}"><hp:ctrl>'
        '<hp:autoNum num="{1}" numType="FOOTNOTE"><hp:autoNumFormat type="DIGIT" suffixChar=")" supscript="0"/>'
        '</hp:autoNum></hp:ctrl><hp:t> </hp:t></hp:run><hp:run charPrIDRef="{0}"><hp:t>{2}</hp:t></hp:run>'
        '</hp:p></hp:subList></hp:footNote></hp:ctrl></hp:run>'
    ).format(char_id, number, text)


class HwpxSourceNumberTest(Base):
    def make_hwpx(self, notes):
        section = (
            '<hs:sec xmlns:hp="p" xmlns:hs="s"><hp:p><hp:run charPrIDRef="1"><hp:secPr><hp:footNotePr/>'
            '</hp:secPr><hp:t>본문</hp:t></hp:run>' + "".join(notes) + '</hp:p></hs:sec>'
        )
        path = self.root / "report.hwpx"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("mimetype", "application/hwp+zip", compress_type=zipfile.ZIP_STORED)
            z.writestr("Contents/header.xml", HWPX_HEADER, compress_type=zipfile.ZIP_DEFLATED)
            z.writestr("Contents/section0.xml", section, compress_type=zipfile.ZIP_DEFLATED)
            z.writestr("Preview/PrvText.txt", "본문[^1][^2]", compress_type=zipfile.ZIP_DEFLATED)
        return path

    def run_hwpx(self, path):
        result = subprocess.run([sys.executable, str(HWPX_SCRIPT), str(path)], capture_output=True)
        return result.returncode, result.stdout.decode("utf-8", "replace"), result.stderr.decode("utf-8", "replace")

    def test_footnotes_become_superscript_runs(self):
        path = self.make_hwpx([hwpx_note(1, 1, "1,2"), hwpx_note(1, 2, "3"), hwpx_note(0, 3, "1")])
        code, out, err = self.run_hwpx(path)
        self.assertEqual(code, 0, err)
        self.assertIn("출처 번호 표시 3개", out)
        self.assertIn("더한 위첨자 글자 모양 2개", out)
        with zipfile.ZipFile(path) as z:
            self.assertEqual(z.namelist()[0], "mimetype")
            self.assertEqual(z.getinfo("mimetype").compress_type, zipfile.ZIP_STORED)
            section = z.read("Contents/section0.xml").decode("utf-8")
            header = z.read("Contents/header.xml").decode("utf-8")
            preview = z.read("Preview/PrvText.txt").decode("utf-8")
        self.assertNotIn("<hp:footNote ", section)
        self.assertIn("<hp:footNotePr/>", section)                     # 쪽 설정은 그대로
        self.assertIn('<hp:run charPrIDRef="2"><hp:t>1,2</hp:t></hp:run>', section)
        self.assertIn('<hp:run charPrIDRef="2"><hp:t>3</hp:t></hp:run>', section)
        self.assertIn('<hp:run charPrIDRef="3"><hp:t>1</hp:t></hp:run>', section)
        self.assertIn('itemCnt="4"', header)
        self.assertIn('<hh:charPr id="2" height="1200" bold="1"><hh:offset hangul="0"/><hh:supscript/></hh:charPr>', header)
        self.assertEqual(preview, "본문")

    def test_footnote_with_other_text_is_rejected(self):
        path = self.make_hwpx([hwpx_note(1, 1, "가 대학, 「지침」(2024)")])
        before = path.read_bytes()
        code, _, err = self.run_hwpx(path)
        self.assertEqual(code, 1)
        self.assertIn("출처 번호가 아닙니다", err)
        self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
