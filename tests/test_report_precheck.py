#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""검토 전 사전 점검(report_precheck.py) 시험."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "draft" / "scripts" / "report_precheck.py"

LEDGER = """| 코드 | 짧은 이름 | 각주 문구 | 구분 |
|------|-----------|-----------|------|
| S-01 | 가 대학(2024) | 가 대학, 「지침」(2024) | 외부 |
| S-02 | 나 대학(2025) | 나 대학, "Policy" (2025) | 외부 |
| S-09 | 현행 학사 규정 | 「학사 규정」 제8조 | 현행 규정 |
| profile | 기관 프로필 | 기관 프로필 | 내부 |
"""

REPORT = """# 시험 보고서
- 유형: 표준 벤치마킹 기획서
- 작성일: 2026-12-01 · 출처 접근일: 2026-12-01
- 분량 목표: A4 5쪽
- 요청 산출물: 사례 비교 · 실행 방안 · 개정(안)
- 근거 표기: [S-nn] 외부 출처

## ① 현황 및 문제 정의
정비가 필요하다 [profile].

## ② 국내외 사례 비교
가 대학은 2024년에 개정했다 [S-01]. 나 대학도 같다 [S-02].

## ③ KDI대학원 환경 및 제약 대조
대학원 과정에 맞다 [profile].

## ④ 실행 방안
- A-1 안내문 정비 [S-01]

## ⑤ 개정(안)
아래 개정(안)은 작성자 초안이다. 소관 부서·법무 검토를 거치지 않았다.

### 5.1 개정 후 전문 — 학사 규정 [S-09]
제8조 ① 이의 신청은 **[선택 1]** 이내에 한다.

### 5.2 선택 사항
| 번호 | 조항 | 정할 내용 | 선택지 | 참고 |
|------|------|-----------|--------|------|
| 선택 1 | 제8조 | 기한 | (가) 7일 / (나) 14일 | [S-02] |

### 5.3 조항별 개정 사유·근거
| 조항 | 구분 | 바뀐 내용 | 대응 방안(④) | 근거 |
|------|------|-----------|--------------|------|
| 제8조 | 개정 | 기한 신설 | A-1 | [S-01] |
"""

SOURCE = "# {} 기관 — 제도\n- 적용 대상: 대학원\n- 인용 검증: {}\n"


class PrecheckTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="kdis 점검 ")
        self.root = Path(self._tmp.name)
        (self.root / "sources").mkdir()
        (self.root / "sources" / "citations.md").write_text(LEDGER, encoding="utf-8")
        for code in ("S-01", "S-02"):
            (self.root / "sources" / (code + "_x.md")).write_text(SOURCE.format(code, "원문 직접"), encoding="utf-8")
        (self.root / "sources" / "S-09_current-x.md").write_text("# S-09 현행 규정 — 학사 규정\n", encoding="utf-8")
        self.write(REPORT)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, text):
        (self.root / "report.md").write_text(text, encoding="utf-8")

    def run_check(self):
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.root)], capture_output=True)
        return result.returncode, result.stdout.decode("utf-8", "replace")

    def test_clean_report_passes(self):
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertIn("오류 0건, 경고 0건", out)

    def test_missing_header_and_section(self):
        self.write(REPORT.replace("- 분량 목표: A4 5쪽\n", "").replace("## ③ KDI대학원 환경 및 제약 대조", "## 기타"))
        code, out = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("`- 분량 목표:` 줄이 없음", out)
        self.assertIn("③ 절 제목이 없음", out)

    def test_code_missing_from_ledger_and_sources(self):
        self.write(REPORT + "\n추가 사례 [S-05]\n")
        code, out = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("대장에 없는 코드 1개: S-05", out)
        self.assertIn("[S-05]에 해당하는 sources/ 파일이 없음", out)

    def test_failed_extraction_used_as_evidence(self):
        (self.root / "sources" / "S-02_x.md").write_text("# S-02 나 대학 — 발췌 실패\n", encoding="utf-8")
        code, out = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("[S-02]은 발췌 실패 기록", out)

    def test_amendment_checks(self):
        self.write(REPORT.replace("아래 개정(안)은 작성자 초안이다. 소관 부서·법무 검토를 거치지 않았다.\n", "")
                   .replace("**[선택 1]** 이내", "**[선택 1]** 이내, [선택 2]회까지"))
        code, out = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("\"작성자 초안\" 안내 줄이 없음", out)
        self.assertIn("선택 사항 표에 없는 번호: 2", out)

    def test_amendment_section_missing(self):
        self.write(REPORT[:REPORT.index("## ⑤")])
        code, out = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("⑤ 개정(안) 절이 없음", out)

    def test_warnings_do_not_fail(self):
        (self.root / "sources" / "S-01_x.md").write_text(SOURCE.format("S-01", "요약 경유"), encoding="utf-8")
        self.write(REPORT.replace("가 대학은 2024년에 개정했다 [S-01].",
                                  "가 대학은 \"모든 과제에 사전 고지를 요구한다\"고 밝혔다 [S-01].\n\n검토는 [S-02]\n"))
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertIn("요약 경유 출처(S-01)를 따옴표로 직접 인용함", out)
        self.assertIn("안내 문장", out)
        self.assertIn("근거 코드가 문장 속 명사처럼 쓰임", out)

    def test_missing_report_is_io_error(self):
        (self.root / "report.md").unlink()
        code, _ = self.run_check()
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
