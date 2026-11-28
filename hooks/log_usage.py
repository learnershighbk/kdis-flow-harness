#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIS Flow Harness — 사용 기록 훅 (PreToolUse: Skill|Agent|Task, UserPromptSubmit).

워크스페이스 안에서 스킬·에이전트가 호출될 때마다 governance/usage_log.jsonl 에 한 줄을 남긴다.
회고(retro)가 이 기록으로 스킬·에이전트의 추가·삭제를 판단한다 (ARCHITECTURE.md 원칙 7).

기록 대상
- Skill 도구 호출: 이 플러그인의 스킬(`kdis-flow-harness:` 접두어)만
- Agent(Task) 도구 호출: 모든 서브에이전트 유형 (범용 에이전트를 얼마나 썼는지가 부족 신호이므로)
- 사용자가 직접 입력한 슬래시 명령: `/kdis-flow-harness:<스킬>` 로 시작하는 입력

기록하지 않는 것: 프롬프트 본문, 검색어, 파일 내용. 이름·시각·세션 ID만 남긴다.

- 워크스페이스가 아닌 폴더에서는 아무것도 하지 않는다.
- 표준 출력에 아무것도 쓰지 않는다 (UserPromptSubmit의 출력은 대화에 섞이기 때문이다).
- 어떤 오류가 나도 도구 실행을 막지 않는다 (항상 종료 코드 0).

요약 보기 (retro용)
    python log_usage.py --summary [--workspace <경로>]
"""
import sys

# Windows 기본 CP949 인코딩 충돌 방지 (ARCHITECTURE.md 3절)
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

import datetime
import json
import re
from pathlib import Path

PLUGIN_PREFIX = "kdis-flow-harness:"
LOG_RELPATH = Path("governance") / "usage_log.jsonl"
_SLASH_RE = re.compile(r"^\s*/(kdis-flow-harness:[a-z0-9_-]+)")


def build_record(payload):
    """훅 페이로드에서 기록할 항목을 뽑는다. 대상이 아니면 None."""
    event = payload.get("hook_event_name", "")
    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input") or {}

    if event == "UserPromptSubmit":
        match = _SLASH_RE.match(str(payload.get("prompt", "")))
        if not match:
            return None
        kind, name = "slash", match.group(1)
    elif tool_name == "Skill":
        name = str(tool_input.get("skill", "")).lstrip("/")
        if not name.startswith(PLUGIN_PREFIX):
            return None
        kind = "skill"
    elif tool_name in ("Agent", "Task"):
        name = str(tool_input.get("subagent_type") or "general-purpose")
        kind = "agent"
    else:
        return None

    return {
        "ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "kind": kind,
        "name": name,
        "session": str(payload.get("session_id", "")),
    }


def record(payload):
    from check_stale import find_workspace  # 같은 hooks/ 폴더

    entry = build_record(payload)
    if entry is None:
        return
    workspace = find_workspace(payload.get("cwd"))
    if workspace is None:
        return
    log_path = workspace / LOG_RELPATH
    with open(log_path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def summarize(workspace_arg):
    from check_stale import find_workspace

    workspace = find_workspace(workspace_arg)
    if workspace is None:
        sys.stderr.write("워크스페이스(INDEX.md와 governance/가 있는 폴더)를 찾지 못했습니다.\n")
        sys.exit(2)
    log_path = workspace / LOG_RELPATH
    if not log_path.is_file():
        print("사용 기록 없음 ({} 이 아직 없습니다)".format(LOG_RELPATH.as_posix()))
        return

    stats = {}
    first = last = None
    total = bad = 0
    with open(log_path, "r", encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
                key = (entry["kind"], entry["name"])
                ts = str(entry["ts"])
            except (ValueError, KeyError, TypeError):
                bad += 1
                continue
            total += 1
            item = stats.setdefault(key, {"count": 0, "sessions": set(), "last": ts})
            item["count"] += 1
            item["sessions"].add(entry.get("session", ""))
            item["last"] = max(item["last"], ts)
            first = ts if first is None else min(first, ts)
            last = ts if last is None else max(last, ts)

    print("사용 기록 {}건 ({} ~ {})".format(total, (first or "")[:10], (last or "")[:10]))
    print("종류 | 이름 | 횟수 | 세션 수 | 마지막 사용")
    for (kind, name), item in sorted(stats.items(), key=lambda kv: (-kv[1]["count"], kv[0])):
        print("{} | {} | {} | {} | {}".format(kind, name, item["count"], len(item["sessions"]), item["last"][:10]))
    if bad:
        print("해석하지 못한 줄 {}건".format(bad))
    print("주의: 슬래시 명령(slash) 기록은 사용자가 직접 입력한 경우만 잡힌다. 기록이 없다고 쓰지 않았다는 뜻은 아닐 수 있다.")


def main():
    if "--summary" in sys.argv[1:]:
        workspace_arg = None
        if "--workspace" in sys.argv:
            idx = sys.argv.index("--workspace")
            if idx + 1 < len(sys.argv):
                workspace_arg = sys.argv[idx + 1]
        summarize(workspace_arg)
        return

    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        return
    record(payload)


if __name__ == "__main__":
    if "--summary" in sys.argv[1:]:
        main()
        sys.exit(0)
    try:
        main()
    except Exception as exc:  # 기록 실패가 작업을 막아서는 안 된다
        sys.stderr.write("[kdis-flow-harness] 사용 기록을 건너뜁니다: {}\n".format(exc))
    sys.exit(0)
