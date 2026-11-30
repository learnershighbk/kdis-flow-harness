#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""훅 스크립트 단독 시험. 저장소 루트에서 실행한다:

    python -m unittest discover -s tests -v

실제 Claude Code 세션 없이, 훅이 받는 JSON 페이로드를 표준 입력으로 넣어 동작을 확인한다.
한글과 공백이 든 임시 폴더를 워크스페이스로 쓴다 (Windows 경로 대응 확인).
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "hooks"

INDEX_TEXT = """# INDEX

- 마지막 갱신: 2026-11-28

## 1. 내부 정책 현안 (`context/issues/`)

| ID | 제목 | 경로 | 상태 | 기준일 | 다음 검토일 | 한 줄 요약 |
|----|------|------|------|--------|-------------|-----------|
| (예시) | 예시 현안 | context/issues/ISS-NNN_슬러그.md | 검토중 | 2020-01-01 | 2021-01-01 | 예시 |
| ISS-001 | 검토일 지난 현안 | context/issues/ISS-001_a.md | 검토중 | 2025-01-10 | 2026-01-10 | 요약 |
| ISS-002 | 아직 유효한 현안 | context/issues/ISS-002_b.md | 시행확정 | 2026-06-01 | 2027-06-01 | 요약 |
| ISS-003 | 폐기된 현안 | context/issues/ISS-003_c.md | 폐기 | 2023-01-01 | 2024-01-01 | 요약 |

## 2. 외부 사례·연수 아카이브 (`archive/`)

| ID | 제목 | 경로 | 출처 기관 | 자료 연도 | 적용 대상 | 상태 | 기준일 | 한 줄 요약 |
|----|------|------|-----------|-----------|-----------|------|--------|-----------|
| ARC-001 | (예시) 예전 템플릿 예시 행 | archive/ARC-001_example.md | ○○대 | YYYY | 공통 | 시행확정 | 2020-01-01 | 예시 |
| ARC-002 | 검토일 칸 없는 오래된 자료 | archive/ARC-002_x.md | 가상대 | 2024 | 대학원 | 검토중 | 2025-03-01 | 요약 |
| ARC-003 | 날짜 없는 자료 | archive/ARC-003_y.md | 가상대 | 2024 | 대학원 | 검토중 | 확인 불가 | 요약 |

## 3. 산출 보고서 (`reports/`)

| 폴더 | 주제 | 작성일 | 검증 결과 | 비고 |
|------|------|--------|-----------|------|
| reports/20200101_x/ | 오래된 보고서 | 2020-01-01 | Pass | |
"""


def run_hook(script, payload=None, args=(), cwd=None):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else b""
    return subprocess.run(
        [sys.executable, str(HOOKS / script), *args],
        input=data,
        capture_output=True,
        cwd=cwd,
    )


def text(raw):
    return raw.decode("utf-8", "replace")


class WorkspaceCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="kdis 시험 ")
        self.root = Path(self._tmp.name)
        self.ws = self.root / "업무 폴더"
        (self.ws / "governance").mkdir(parents=True)
        (self.ws / "context").mkdir()
        (self.ws / "INDEX.md").write_text(INDEX_TEXT, encoding="utf-8")
        self.other = self.root / "다른 프로젝트"
        self.other.mkdir()

    def tearDown(self):
        self._tmp.cleanup()


class CheckStaleTest(WorkspaceCase):
    def stale_ids(self, *extra):
        result = run_hook("check_stale.py", args=("--workspace", str(self.ws), "--json", *extra))
        self.assertEqual(result.returncode, 0, text(result.stderr))
        return [item["id"] for item in json.loads(text(result.stdout))["stale"]]

    def test_review_date_and_fallback(self):
        # ISS-001: 다음 검토일 경과 / ARC-002: 칸이 없어 기준일 + 365일로 판정
        self.assertEqual(self.stale_ids("--today", "2026-11-28"), ["ISS-001", "ARC-002"])

    def test_skips_example_discarded_and_undated(self):
        ids = self.stale_ids("--today", "2030-01-01")
        self.assertNotIn("(예시)", ids)
        self.assertNotIn("ARC-001", ids)  # 예전 템플릿의 (예시) 제목 행
        self.assertNotIn("ISS-003", ids)  # 폐기
        self.assertNotIn("ARC-003", ids)  # 날짜 없음
        self.assertIn("ISS-002", ids)

    def test_header_review_date_when_index_has_no_column(self):
        # 예전 색인(검토일 칸 없음): "아직 유효" 답으로 문서 헤더의 검토일만 연장된 경우
        (self.ws / "archive").mkdir()
        (self.ws / "archive" / "ARC-002_x.md").write_text(
            "---\nid: ARC-002\n기준일: 2025-03-01\n다음 검토일: 2027-11-28\n---\n\n본문\n", encoding="utf-8"
        )
        self.assertEqual(self.stale_ids("--today", "2026-11-28"), ["ISS-001"])
        # 헤더의 검토일도 지나면 다시 노후로 잡힌다
        self.assertIn("ARC-002", self.stale_ids("--today", "2028-01-01"))

    def test_header_outside_workspace_is_ignored(self):
        outside = self.root / "밖.md"
        outside.write_text("---\n다음 검토일: 2099-01-01\n---\n", encoding="utf-8")
        index = (self.ws / "INDEX.md").read_text(encoding="utf-8").replace("archive/ARC-002_x.md", "../밖.md")
        (self.ws / "INDEX.md").write_text(index, encoding="utf-8")
        self.assertIn("ARC-002", self.stale_ids("--today", "2026-11-28"))

    def test_new_archive_heading(self):
        # 새 템플릿의 2절 제목("외부·공개 자료 아카이브")에서도 같은 결과
        index = (self.ws / "INDEX.md").read_text(encoding="utf-8").replace(
            "## 2. 외부 사례·연수 아카이브", "## 2. 외부·공개 자료 아카이브"
        )
        (self.ws / "INDEX.md").write_text(index, encoding="utf-8")
        self.assertEqual(self.stale_ids("--today", "2026-11-28"), ["ISS-001", "ARC-002"])

    def test_nothing_stale(self):
        self.assertEqual(self.stale_ids("--today", "2025-12-31"), [])

    def test_missing_workspace(self):
        result = run_hook("check_stale.py", args=("--workspace", str(self.other)), cwd=str(self.other))
        self.assertEqual(result.returncode, 2)


class SessionStartTest(WorkspaceCase):
    def run_start(self, cwd):
        payload = {"hook_event_name": "SessionStart", "source": "startup", "cwd": str(cwd)}
        result = run_hook("session_start.py", payload, cwd=str(cwd))
        self.assertEqual(result.returncode, 0, text(result.stderr))
        return text(result.stdout)

    def test_silent_outside_workspace(self):
        self.assertEqual(self.run_start(self.other), "")

    def test_counts(self):
        inbox = self.ws / "inbox"
        (inbox / "_보류").mkdir(parents=True)
        (inbox / "새 자료 1.pdf").write_bytes(b"x")
        (inbox / "새 자료 2.docx").write_bytes(b"x")
        (inbox / "~$임시.docx").write_bytes(b"x")  # 오피스 잠금 파일은 세지 않는다
        (inbox / "_보류" / "애매한 자료.pdf").write_bytes(b"x")
        out = self.run_start(self.ws)
        self.assertIn("새 자료 2건", out)
        self.assertIn("답을 기다리는 자료 1건", out)
        self.assertIn("검토일이 지난 문서", out)

    def test_silent_when_nothing_to_report(self):
        (self.ws / "INDEX.md").write_text("# INDEX\n", encoding="utf-8")
        (self.ws / "inbox").mkdir()
        self.assertEqual(self.run_start(self.ws), "")

    def test_bad_payload_does_not_fail(self):
        result = subprocess.run(
            [sys.executable, str(HOOKS / "session_start.py")], input=b"not json", capture_output=True, cwd=str(self.other)
        )
        self.assertEqual(result.returncode, 0)


class LogUsageTest(WorkspaceCase):
    def log_lines(self):
        path = self.ws / "governance" / "usage_log.jsonl"
        if not path.is_file():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def send(self, payload, cwd=None):
        payload = dict(payload, cwd=str(cwd or self.ws), session_id="s1")
        result = run_hook("log_usage.py", payload, cwd=str(cwd or self.ws))
        self.assertEqual(result.returncode, 0, text(result.stderr))
        self.assertEqual(result.stdout, b"")  # 표준 출력은 항상 비어 있어야 한다
        return result

    def test_records_skill_agent_and_slash(self):
        self.send({"hook_event_name": "PreToolUse", "tool_name": "Skill", "tool_input": {"skill": "kdis-flow-harness:draft"}})
        self.send(
            {"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_input": {"subagent_type": "kdis-flow-harness:source-extractor"}}
        )
        self.send({"hook_event_name": "PreToolUse", "tool_name": "Task", "tool_input": {"prompt": "임시 지시"}})
        self.send({"hook_event_name": "UserPromptSubmit", "prompt": "/kdis-flow-harness:retro 내부 사업명이 든 인자"})
        lines = self.log_lines()
        self.assertEqual(
            [(e["kind"], e["name"]) for e in lines],
            [
                ("skill", "kdis-flow-harness:draft"),
                ("agent", "kdis-flow-harness:source-extractor"),
                ("agent", "general-purpose"),
                ("slash", "kdis-flow-harness:retro"),
            ],
        )
        raw = (self.ws / "governance" / "usage_log.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("내부 사업명", raw)  # 프롬프트 본문은 기록하지 않는다
        self.assertNotIn("임시 지시", raw)

    def test_ignores_other_skills_prompts_and_tools(self):
        self.send({"hook_event_name": "PreToolUse", "tool_name": "Skill", "tool_input": {"skill": "other-plugin:thing"}})
        self.send({"hook_event_name": "UserPromptSubmit", "prompt": "보고서 써 줘 /kdis-flow-harness:draft 는 아님"})
        self.send({"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": "x"}})
        self.assertEqual(self.log_lines(), [])

    def test_no_log_outside_workspace(self):
        self.send(
            {"hook_event_name": "PreToolUse", "tool_name": "Skill", "tool_input": {"skill": "kdis-flow-harness:draft"}},
            cwd=self.other,
        )
        self.assertFalse((self.other / "governance").exists())
        self.assertEqual(self.log_lines(), [])

    def test_summary(self):
        for _ in range(2):
            self.send({"hook_event_name": "PreToolUse", "tool_name": "Skill", "tool_input": {"skill": "kdis-flow-harness:draft"}})
        result = run_hook("log_usage.py", args=("--summary", "--workspace", str(self.ws)))
        self.assertEqual(result.returncode, 0, text(result.stderr))
        self.assertIn("skill | kdis-flow-harness:draft | 2 | 1 |", text(result.stdout))


class QueryLeakTest(WorkspaceCase):
    def setUp(self):
        super().setUp()
        terms = {
            "terms": ["(예시) 내부 사업 코드명", "가온누리 프로젝트"],
            "patterns": [{"regex": "시험안건\\s*제?\\d+호", "description": "시험 패턴"}],
            "allowlist": ["KDI", "KDIS"],
        }
        (self.ws / "governance" / "sensitive_terms.json").write_text(json.dumps(terms, ensure_ascii=False), encoding="utf-8")

    def code(self, tool, tool_input):
        payload = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "cwd": str(self.ws)}
        return run_hook("check_query_leak.py", payload, cwd=str(self.ws)).returncode

    def test_blocks_terms_and_patterns(self):
        self.assertEqual(self.code("WebSearch", {"query": "가온누리프로젝트 해외 대학"}), 2)
        self.assertEqual(self.code("WebSearch", {"query": "시험안건 제12호 검토"}), 2)
        url = "https://example.com/?q=%EA%B0%80%EC%98%A8%EB%88%84%EB%A6%AC+%ED%94%84%EB%A1%9C%EC%A0%9D%ED%8A%B8"
        self.assertEqual(self.code("WebFetch", {"url": url}), 2)

    def test_passes_general_queries(self):
        self.assertEqual(self.code("WebSearch", {"query": "대학원 마이크로크리덴셜 해외 사례"}), 0)
        self.assertEqual(self.code("WebSearch", {"query": "KDI School 학위과정"}), 0)

    def test_blocks_sensitive_prompt(self):
        prompt = "가온누리 프로젝트와 비슷한 제도가 있는지 요약해 줘"
        self.assertEqual(self.code("WebFetch", {"url": "https://example.com/policy", "prompt": prompt}), 2)
        self.assertEqual(self.code("WebFetch", {"url": "https://example.com/policy", "prompt": "학위 제도를 요약해 줘"}), 0)

    def test_template_default_patterns(self):
        template = HOOKS.parent / "templates" / "sensitive_terms.template.json"
        (self.ws / "governance" / "sensitive_terms.json").write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(self.code("WebSearch", {"query": "[대외비] 학사 개편안 해외 사례"}), 2)
        self.assertEqual(self.code("WebSearch", {"query": "[비공개] 위원회 안건"}), 2)
        self.assertEqual(self.code("WebSearch", {"query": "[내부검토용] 등록금 조정"}), 2)
        self.assertEqual(self.code("WebSearch", {"query": "대외비 문서 관리 지침 해외 사례"}), 0)

    def test_broken_terms_file_fails_closed(self):
        (self.ws / "governance" / "sensitive_terms.json").write_text("{깨진 JSON", encoding="utf-8")
        self.assertEqual(self.code("WebSearch", {"query": "아무 검색어"}), 2)


if __name__ == "__main__":
    unittest.main()
