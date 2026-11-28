#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIS Flow Harness — 세션 시작 알림 훅 (SessionStart).

워크스페이스에서 세션이 시작될 때 다음 건수를 세어, 하나라도 있으면 한 번 알린다.
- inbox/ 에 새로 들어온 자료 (inbox/_보류/ 제외)
- inbox/_보류/ 에서 사람의 답을 기다리는 자료
- context/ 1계층 문서의 `자동 반영·확인 대기` 항목
- INDEX.md 에서 검토일이 지난 문서 (check_stale.py)

이 훅은 건수만 센다. 파일을 읽어 분류하거나 옮기지 않는다. 처리는 사용자가 동의한 뒤
ingest(inbox 모드)·retro 스킬이 한다.

- 워크스페이스가 아닌 폴더에서는 아무것도 출력하지 않는다.
- 어떤 오류가 나도 세션을 막지 않는다 (항상 종료 코드 0).
"""
import sys

# Windows 기본 CP949 인코딩 충돌 방지 (ARCHITECTURE.md 3절)
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

import json
from pathlib import Path

PENDING_MARK = "〔자동 반영·확인 대기"
HOLD_DIR = "_보류"
TIER1_FILES = ("profile.md", "constraints.md", "glossary.md")
IGNORED_NAMES = {".gitkeep", ".ds_store", "thumbs.db", "desktop.ini"}


def is_material(path):
    name = path.name
    return path.is_file() and not name.startswith((".", "~$")) and name.lower() not in IGNORED_NAMES


def count_files(folder, recursive=False):
    if not folder.is_dir():
        return 0
    entries = folder.rglob("*") if recursive else folder.iterdir()
    return sum(1 for p in entries if is_material(p))


def count_pending(workspace):
    total = 0
    for name in TIER1_FILES:
        path = workspace / "context" / name
        if not path.is_file():
            continue
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                # 머리말 안내문(인용 블록 '>')에 적힌 표시 형식 설명은 세지 않는다.
                total += sum(line.count(PENDING_MARK) for line in f if not line.lstrip().startswith(">"))
        except OSError:
            continue
    return total


def main():
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        payload = {}

    from check_stale import find_stale, find_workspace  # 같은 hooks/ 폴더

    workspace = find_workspace(payload.get("cwd"))
    if workspace is None:
        return

    inbox = workspace / "inbox"
    held = count_files(inbox / HOLD_DIR, recursive=True)
    new_items = count_files(inbox, recursive=True) - held
    pending = count_pending(workspace)
    try:
        stale = len(find_stale(workspace))
    except Exception:
        stale = 0

    if not (new_items or held or pending or stale):
        return

    lines = ["[kdis-flow-harness] 워크스페이스 지식 관리 알림 (세션 시작 시 한 번)"]
    if new_items:
        lines.append(
            "- inbox/ 새 자료 {}건: 사용자에게 \"새 자료 {}건, 정리할까요?\"라고 한 번 묻는다. "
            "동의하면 ingest 스킬을 인자 없이(inbox 모드) 실행한다.".format(new_items, new_items)
        )
    if held:
        lines.append("- inbox/_보류/ 답을 기다리는 자료 {}건: 건수만 알린다.".format(held))
    if pending:
        lines.append(
            "- context/ 자동 반영·확인 대기 항목 {}건: 건수를 알리고 [확인 / 수정 / 되돌리기]를 요청한다.".format(pending)
        )
    if stale:
        lines.append(
            "- 검토일이 지난 문서 {}건: 건수만 알린다. 정리 여부는 draft 착수 때나 retro에서 묻는다.".format(stale)
        )
    lines.append(
        "사용자의 첫 요청을 처리하면서 위 내용을 짧게 한 번만 전한다. "
        "사용자가 동의하기 전에는 파일을 옮기거나 고치지 않는다."
    )
    print("\n".join(lines))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # 알림 실패가 세션을 막아서는 안 된다
        sys.stderr.write("[kdis-flow-harness] 세션 시작 알림을 건너뜁니다: {}\n".format(exc))
    sys.exit(0)
