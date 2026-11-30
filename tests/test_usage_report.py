#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""작업 시간·토큰 집계 스크립트(usage_report.py) 시험."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "draft" / "scripts" / "usage_report.py"
SESSION = "11111111-2222-3333-4444-555555555555"


def assistant(msg_id, stamp, inp, cache_new, out, cache_read, sidechain=False):
    return {
        "type": "assistant", "timestamp": stamp, "isSidechain": sidechain,
        "message": {"id": msg_id, "content": [{"type": "text", "text": "비밀 본문"}],
                    "usage": {"input_tokens": inp, "cache_creation_input_tokens": cache_new,
                              "output_tokens": out, "cache_read_input_tokens": cache_read}},
    }


def write_jsonl(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries), encoding="utf-8")


class UsageReportTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="kdis 집계 ")
        root = Path(self._tmp.name)
        self.workspace = root / "업무 폴더"
        (self.workspace / "governance").mkdir(parents=True)
        (self.workspace / "INDEX.md").write_text("# 색인\n", encoding="utf-8")
        self.claude = root / "claude home"
        project = self.claude / "projects" / "C--work"
        write_jsonl(project / (SESSION + ".jsonl"), [
            assistant("old", "2026-11-30T00:10:00.000Z", 900, 900, 900, 900),          # 요청 전 — 세지 않음
            {"type": "user", "timestamp": "2026-11-30T01:00:05.000Z", "message": {"content": "요청"}},
            assistant("m1", "2026-11-30T01:00:10.000Z", 10, 100, 5, 1000),
            assistant("m1", "2026-11-30T01:00:11.000Z", 10, 100, 20, 1000),            # 같은 응답의 둘째 줄
            assistant("m2", "2026-11-30T01:30:00.000Z", 5, 50, 30, 2000),
            {"type": "user", "timestamp": "2026-11-30T02:05:00.000Z", "message": {"content": "끝"}},
        ])
        sub = project / SESSION / "subagents"
        write_jsonl(sub / "agent-a1.jsonl", [assistant("s1", "2026-11-30T01:10:00.000Z", 1, 10, 100, 500, True)])
        (sub / "agent-a1.meta.json").write_text(json.dumps({"agentType": "kdis-flow-harness:source-extractor"}), encoding="utf-8")
        write_jsonl(sub / "agent-a2.jsonl", [assistant("s2", "2026-11-30T01:20:00.000Z", 2, 20, 200, 600, True)])
        (sub / "agent-a2.meta.json").write_text(json.dumps({"agentType": "kdis-flow-harness:source-extractor"}), encoding="utf-8")
        self.log = self.workspace / "governance" / "usage_log.jsonl"
        write_jsonl(self.log, [
            {"ts": "2026-11-29T09:00:00+09:00", "kind": "slash", "name": "kdis-flow-harness:draft", "session": "older"},
            {"ts": "2026-11-30T10:00:00+09:00", "kind": "slash", "name": "kdis-flow-harness:draft", "session": SESSION},
            {"ts": "2026-11-30T10:20:00+09:00", "kind": "agent", "name": "kdis-flow-harness:source-extractor", "session": SESSION},
        ])

    def tearDown(self):
        self._tmp.cleanup()

    def run_script(self, *extra):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=str(self.claude))
        env.pop("CLAUDE_PROJECT_DIR", None)
        result = subprocess.run([sys.executable, str(SCRIPT), "--workspace", str(self.workspace), *extra],
                                capture_output=True, env=env)
        return result.returncode, result.stdout.decode("utf-8", "replace"), result.stderr.decode("utf-8", "replace")

    def test_totals_split_main_and_subagents(self):
        code, out, err = self.run_script()
        self.assertEqual(code, 0, err)
        # 10:00(+09:00) = 01:00Z 이후만 센다. m1은 한 번만, 마지막 줄의 값으로.
        self.assertIn("| 메인 | 2 | 15 | 150 | 50 | 215 | 3,000 |", out)
        self.assertIn("| 서브: kdis-flow-harness:source-extractor ×2 | 2 | 3 | 30 | 300 | 333 | 1,100 |", out)
        self.assertIn("| 전체 | 4 | 18 | 180 | 350 | 548 | 4,100 |", out)
        self.assertIn("(1시간 5분)", out)
        self.assertIn("사용 기록의 마지막 draft 호출", out)

    def test_output_has_no_conversation_text(self):
        _, out, _ = self.run_script()
        self.assertNotIn("비밀 본문", out)

    def test_since_override(self):
        code, out, _ = self.run_script("--since", "2026-11-30T01:15:00Z")
        self.assertEqual(code, 0)
        self.assertIn("| 메인 | 1 | 5 | 50 | 30 | 85 | 2,000 |", out)
        self.assertIn("×1", out)

    def test_missing_transcript_exits_2(self):
        code, _, err = self.run_script("--session", "no-such-session")
        self.assertEqual(code, 2)
        self.assertIn("찾지 못했습니다", err)

    def test_no_draft_record_exits_2(self):
        self.log.write_text("", encoding="utf-8")
        code, _, _ = self.run_script()
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
