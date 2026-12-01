#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""HTML 조판 스크립트(md_to_html.py) 시험."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "html" / "scripts" / "md_to_html.py"
CITE = ROOT / "skills" / "draft" / "scripts" / "cite_footnotes.py"

LEDGER = """| 코드 | 짧은 이름 | 각주 문구 | 구분 |
|------|-----------|-----------|------|
| S-01 | 가 대학(2024) | 가 대학, 「지침」(2024), https://example.org/a | 외부 |
| S-02 | 나 대학(2025) | 나 대학, "Policy" (2025), https://example.org/b | 외부 |
| S-09 | 현행 학사 규정 | 「학사 규정」 제8조 | 현행 규정 |
| profile | 기관 프로필 | 기관 프로필(context/profile.md) | 내부 |
"""

REPORT = """# 시험 보고서
- 유형: 표준 벤치마킹 기획서
- 근거 표기: [S-nn] 외부 출처 · [profile] 기관 기본 문서

## ① 현황 및 문제 정의
기준이 **없다** [profile]. <script>alert(1)</script>

## ② 국내외 사례 비교
### 2.1 사례별 요약
#### 가 대학 [S-01]
- 적용 대상: 대학원
#### 나 대학 [S-02]
- 적용 대상: 공통

### 2.2 비교 매트릭스
| 기관 | 적용 대상 | 근거 |
|------|-----------|------|
| 가 대학 | 대학원 | [S-01] |
| 나 대학 | 공통 | [S-02] |

## ③ 환경 및 제약 대조
| 사례 | 이식 가능성 |
|------|-------------|
| 가 대학 | 가능 |
| 나 대학 | 조건부 |

**시행 전 점검**

- [ ] 안내문 초안 확인 (작성자 제안)
- [x] 교수 수용성 미확인 항목 정리

| 기관 | 제도 | 시행 연도 | 비고 |
|------|------|-----------|------|
| 가 대학 | 수준 표기 | 2024 | 확인 불가 [S-01] |

> Students may use generative AI tools only where the instructor permits. [S-02]

> 한글 인용문은 복사 단추를 붙이지 않는다.

## ④ 실행 방안
### A. 팀 단독 시행
- A-1 안내문 정비 [S-01]
### B. 위원회 심의
- B-1 기한 신설 [S-02]

## ⑤ 개정(안)
아래 개정(안)은 작성자 초안이다. 소관 부서·법무 검토를 거치지 않았다.

### 5.1 개정 후 전문 — 학사 규정 [S-09]
#### 영문본
Article 8 within **[선택 1]**.
#### 국문본
제8조 **[선택 1]** 이내.

### 5.2 선택 사항
| 번호 | 조항 | 선택지 |
|------|------|--------|
| 선택 1 | 제8조 | 7일 / 14일 |
"""


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="kdis html ")
        self.root = Path(self._tmp.name)
        (self.root / "sources").mkdir()
        (self.root / "sources" / "citations.md").write_text(LEDGER, encoding="utf-8")
        (self.root / "sources" / "S-01_a.md").write_text(
            "# S-01 가 대학 — 지침\n- 적용 대상: 대학원\n- 원문 인용:\n  > \"Instructors must state the level.\"\n", encoding="utf-8")
        (self.root / "sources" / "S-09_current-x.md").write_text("# S-09 현행 규정\n- 원문:\n  > 비공개 조문 원문\n", encoding="utf-8")
        (self.root / "report.md").write_text(REPORT, encoding="utf-8")
        self.out = self.root / "report.html"

    def tearDown(self):
        self._tmp.cleanup()

    def run_py(self, script, *args):
        result = subprocess.run([sys.executable, str(script)] + [str(a) for a in args], capture_output=True)
        return result.returncode, result.stdout.decode("utf-8", "replace"), result.stderr.decode("utf-8", "replace")

    def build(self, *extra, external=False):
        fn = self.root / "report.fn.md"
        args = [self.root / "report.md", "--citations", self.root / "sources" / "citations.md", "-o", fn, "--force"]
        code, _, err = self.run_py(CITE, *(args + (["--external"] if external else [])))
        self.assertEqual(code, 0, err)
        code, out, err = self.run_py(SCRIPT, fn, "-o", self.out, "--sources", self.root / "sources", "--force", *extra)
        self.assertEqual(code, 0, err)
        return self.out.read_text(encoding="utf-8"), out


class HtmlTest(Base):
    def test_single_file_without_external_loads(self):
        page, summary = self.build()
        self.assertIsNone(re.search(r"<script[^>]+src=|<link[^>]+href=|@import|<img[^>]+src=\"http", page))
        self.assertNotIn("<script>alert(1)</script>", page)          # 본문 속 태그는 글자로
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertIn("본문에 남은 근거 코드 0개", summary)
        self.assertIn("본문에 없는 것 0개", summary)
        self.assertNotIn("[경고]", summary)

    def test_source_name_chips_and_source_panel(self):
        page, summary = self.build()
        self.assertIn("출처 표시: 출처 이름 칩", summary)
        self.assertNotIn('<sup class="fn">', page)                    # 번호 대신 이름 칩
        self.assertNotIn('id="footnotes"', page)
        self.assertIn('<a class="chip" href="#src-S-01" title="가 대학, 「지침」(2024), https://example.org/a" '
                      'data-codes="S-01">가 대학(2024)</a>', page)     # title 속 주소가 링크로 바뀌지 않는다
        self.assertIn('data-codes="profile">기관 프로필</a>', page)
        self.assertGreaterEqual(page.count('data-codes="S-01">가 대학(2024)</a>'), 3)   # 다시 인용해도 같은 이름
        for code in ("S-01", "S-02", "S-09", "profile"):
            self.assertIn('id="src-{}"'.format(code), page)
        self.assertIn("Instructors must state the level.", page)     # 외부 출처는 sources/ 내용을 싣는다
        self.assertNotIn("비공개 조문 원문", page)                    # 현행 규정·내부는 대장 문구만
        self.assertNotIn("context/profile.md", page)                 # 내부 경로는 싣지 않는다
        self.assertIn('data-codes="S-01"', page)

    def test_tabs_grid_badges_and_amendment(self):
        page, _ = self.build()
        self.assertEqual(page.count('<div class="tabs">'), 2)          # 사례별 요약, 개정 후 전문
        self.assertIn('data-title="가 대학"', page)                    # 탭 이름에 각주 표시가 없다
        self.assertEqual(page.count('<div class="grid2">'), 1)
        self.assertIn('<span class="badge b-ok">가능</span>', page)
        self.assertIn('<span class="badge b-grad">대학원</span>', page)
        self.assertIn('class="top amend"', page)
        self.assertIn('<p class="draftnote">', page)
        self.assertIn('<a class="sel" href="#sel-1">[선택 1]</a>', page)
        self.assertIn('<tr id="sel-1">', page)
        self.assertIn('<p class="tsrc">※ 자료: <a href="#src-S-01" class="chip"', page)

    def test_numbers_when_ledger_is_missing(self):
        fn = self.root / "report.fn.md"
        self.build()
        code, out, err = self.run_py(SCRIPT, fn, "-o", self.out, "--force")      # --sources 없음 → 대장 없음
        self.assertEqual(code, 0, err)
        page = self.out.read_text(encoding="utf-8")
        self.assertIn("출처 표시: 번호", out)
        self.assertEqual(len(re.findall(r'<sup class="fn">', page)), len(re.findall(r'<li id="fn-\d+"', page)))
        self.assertNotIn('class="chip" href="#src-S-01" title', page)

    def test_wide_tables_become_cards_without_scroll_box(self):
        page, summary = self.build()
        self.assertNotIn('class="scroll"', page)
        self.assertNotIn("overflow-x:auto", page)
        self.assertEqual(page.count('<table class="wide">'), 1)        # 4열 표만 카드형
        self.assertIn("카드형 표 1개", summary)
        self.assertIn('<td data-label="시행 연도">2024</td>', page)
        self.assertIn('<td data-label="이식 가능성"><span class="badge b-ok">가능</span></td>', page)
        self.assertIn("table.wide tbody{display:grid", page)
        self.assertIn("word-break:keep-all", page)
        self.assertIn("prefers-color-scheme:dark", page)

    def test_tags_checklist_copy_and_subhead(self):
        page, _ = self.build()
        self.assertIn('<span class="tag note">(작성자 제안)</span>', page)
        self.assertIn('<span class="tag warn">수용성 미확인</span>', page)
        self.assertIn('<span class="tag warn">확인 불가</span>', page)
        self.assertEqual(page.count('<li class="task">'), 2)
        self.assertEqual(page.count('<input type="checkbox" checked>'), 1)
        self.assertEqual(page.count('<blockquote class="copyable">'), 1)   # 영문 인용 상자만
        self.assertIn('<p class="subhead"><strong>시행 전 점검</strong></p>', page)
        self.assertIn('class="totop"', page)
        for chip_title in re.findall(r'<a class="chip"[^>]*title="([^"]*)"', page):
            self.assertNotIn("<", chip_title)                          # 꼬리표·링크가 속성 안에 들어가지 않는다

    def test_org_line_and_banner_text_are_options(self):
        page, _ = self.build()
        self.assertNotIn('class="org"', page)                         # 기관 문구를 스크립트에 적어 두지 않는다
        self.assertNotIn('class="banner"', page)
        page, _ = self.build("--org", "가상 대학원 교학팀", "--draft", "회의용 초안")
        self.assertIn('<p class="org">가상 대학원 교학팀</p>', page)
        self.assertIn('<div class="banner">회의용 초안</div>', page)

    def test_cards_verdict_and_draft_banner(self):
        cards = self.root / "report.cards.json"
        cards.write_text(json.dumps({"cards": [{"label": "문제 정의", "text": "기준이 없음", "section": "①"}]},
                                    ensure_ascii=False), encoding="utf-8")
        page, summary = self.build("--cards", cards, "--verdict", "Needs Revision", "--draft")
        self.assertIn('<a href="#sec-1"><b>문제 정의</b>기준이 없음</a>', page)
        self.assertIn("검토 판정: Needs Revision", page)
        self.assertIn('<div class="banner">검토 미통과 초안</div>', page)
        self.assertIn("요약 카드 1장", summary)

    def test_card_pointing_to_missing_section_fails(self):
        cards = self.root / "report.cards.json"
        cards.write_text('{"cards": [{"label": "x", "text": "y", "section": "없는 절"}]}', encoding="utf-8")
        fn = self.root / "report.fn.md"
        self.build()
        code, _, err = self.run_py(SCRIPT, fn, "-o", self.out, "--cards", cards, "--force")
        self.assertEqual(code, 1)
        self.assertIn("없는 절", err)

    def test_external_hides_internal_sources(self):
        page, _ = self.build(external=True)
        self.assertNotIn("기관 프로필", page)
        self.assertNotIn('id="src-profile"', page)
        self.assertIn("내부 자료 1건", page)

    def test_report_without_ledger_shows_codes_as_superscripts(self):
        code, out, err = self.run_py(SCRIPT, self.root / "report.md", "-o", self.out, "--sources", self.root / "sources")
        self.assertEqual(code, 0, err)
        page = self.out.read_text(encoding="utf-8")
        self.assertIn('<sup class="fn"><a href="#src-S-01" data-codes="S-01">S-01</a></sup>', page)
        self.assertIn('id="src-S-01"', page)

    def test_existing_output_needs_force(self):
        self.build()
        code, _, _ = self.run_py(SCRIPT, self.root / "report.fn.md", "-o", self.out)
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
