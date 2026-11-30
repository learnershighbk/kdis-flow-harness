#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIS Flow Harness — 작업 시간·토큰 사용량 집계 (draft 완료 보고용).

워크스페이스의 사용 기록(governance/usage_log.jsonl)에서 마지막 draft 호출의 세션과 시각을 찾고,
그 세션의 Claude Code 기록(jsonl)에서 그 시각 이후의 사용량(usage)을 메인·서브에이전트로 나눠 더한다.

읽는 것은 시각과 사용량 숫자, 서브에이전트 유형 이름뿐이다. 대화 내용은 읽어 내보내지 않는다.

사용법
    python usage_report.py --workspace <워크스페이스 루트> [--session <세션 ID>] [--since <ISO 시각>]

집계 기준
  - 합계 = 입력 + 캐시 생성 + 출력. 캐시 읽기는 따로 적는다(같은 맥락을 다시 읽는 양이라 합치면 부풀려진다).
  - 한 응답이 기록에 여러 줄로 나뉘어 있어도 응답 ID로 한 번만 센다.
  - 작업 시간은 요청 시각부터 기록의 마지막 시각까지다. 승인 게이트에서 답을 기다린 시간이 들어 있다.

종료 코드: 0 성공 / 2 기록을 찾지 못함
"""
import sys

for _stream in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

import argparse
import datetime
import json
import os
from pathlib import Path

SKILL_NAMES = ("kdis-flow-harness:draft",)
FIELDS = ("input_tokens", "cache_creation_input_tokens", "output_tokens", "cache_read_input_tokens")
LOG_RELPATH = Path("governance") / "usage_log.jsonl"


def parse_time(text):
    """ISO 시각을 시간대가 있는 datetime으로 바꾼다. 실패하면 None."""
    if not text:
        return None
    try:
        value = datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    if value.tzinfo is None:
        value = value.astimezone()
    return value


def find_workspace(start):
    """start → 상위 폴더 순으로 워크스페이스(INDEX.md + governance/)를 찾는다."""
    begin = Path(start or os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd()).resolve()
    for folder in (begin, *begin.parents):
        if (folder / "INDEX.md").is_file() and (folder / "governance").is_dir():
            return folder
    return None


def last_invocation(log_path, names=SKILL_NAMES):
    """사용 기록에서 마지막 호출의 (세션 ID, 시각)을 찾는다. 없으면 (None, None)."""
    found = (None, None)
    try:
        with open(log_path, "r", encoding="utf-8-sig") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if entry.get("name") in names and entry.get("kind") in ("slash", "skill"):
                    found = (str(entry.get("session") or "") or None, parse_time(entry.get("ts")))
    except OSError:
        pass
    return found


def read_usage(path, since=None):
    """기록 파일 하나의 사용량을 더한다. 응답 ID가 같은 줄은 한 번만 센다."""
    by_message = {}
    first = last = None
    try:
        f = open(path, "r", encoding="utf-8", errors="replace")
    except OSError:
        return {"responses": 0, "first": None, "last": None, "sidechain": {}, **{k: 0 for k in FIELDS}}
    with f:
        for no, line in enumerate(f):
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if not isinstance(entry, dict):
                continue
            stamp = parse_time(entry.get("timestamp"))
            if stamp is None or (since is not None and stamp < since):
                continue
            first = stamp if first is None else min(first, stamp)
            last = stamp if last is None else max(last, stamp)
            message = entry.get("message")
            if entry.get("type") != "assistant" or not isinstance(message, dict):
                continue
            usage = message.get("usage")
            if not isinstance(usage, dict):
                continue
            key = message.get("id") or "line-{}".format(no)
            by_message[key] = (bool(entry.get("isSidechain")), usage)

    total = {k: 0 for k in FIELDS}
    side = {k: 0 for k in FIELDS}
    responses = side_responses = 0
    for is_side, usage in by_message.values():
        target = side if is_side else total
        for k in FIELDS:
            try:
                target[k] += int(usage.get(k) or 0)
            except (TypeError, ValueError):
                pass
        if is_side:
            side_responses += 1
        else:
            responses += 1
    side["responses"] = side_responses
    return {"responses": responses, "first": first, "last": last, "sidechain": side, **total}


def add(a, b):
    return {k: a.get(k, 0) + b.get(k, 0) for k in FIELDS + ("responses",)}


def find_transcript(claude_dir, session):
    hits = sorted(Path(claude_dir, "projects").glob("*/{}.jsonl".format(session)))
    return hits[0] if hits else None


def agent_type(agent_file):
    meta = agent_file.with_name(agent_file.stem + ".meta.json")
    try:
        return str(json.loads(meta.read_text(encoding="utf-8")).get("agentType") or "서브에이전트")
    except (OSError, ValueError, AttributeError):
        return "서브에이전트"


def collect(transcript, since=None):
    """메인 기록과 서브에이전트 기록을 모아 집계한다."""
    main = read_usage(transcript, since)
    agents = {}  # 유형 → {"count": n, 사용량...}
    sub_dir = transcript.with_suffix("") / "subagents"
    for agent_file in sorted(sub_dir.glob("*.jsonl")) if sub_dir.is_dir() else []:
        usage = read_usage(agent_file, since)
        merged = add(usage, usage["sidechain"])
        if merged["responses"] == 0:
            continue
        item = agents.setdefault(agent_type(agent_file), {"count": 0, "responses": 0, **{k: 0 for k in FIELDS}})
        item["count"] += 1
        for k in FIELDS + ("responses",):
            item[k] += merged[k]
    # 예전 형식: 서브에이전트가 메인 기록 안에 섞여 있는 경우
    if main["sidechain"]["responses"]:
        item = agents.setdefault("서브에이전트", {"count": 0, "responses": 0, **{k: 0 for k in FIELDS}})
        for k in FIELDS + ("responses",):
            item[k] += main["sidechain"][k]
    return main, agents


def fmt(n):
    return "{:,}".format(n)


def row(label, data):
    total = data["input_tokens"] + data["cache_creation_input_tokens"] + data["output_tokens"]
    return "| {} | {} | {} | {} | {} | {} | {} |".format(
        label, fmt(data["responses"]), fmt(data["input_tokens"]), fmt(data["cache_creation_input_tokens"]),
        fmt(data["output_tokens"]), fmt(total), fmt(data["cache_read_input_tokens"]))


def duration_text(seconds):
    minutes = max(0, int(round(seconds / 60)))
    hours, minutes = divmod(minutes, 60)
    return "{}시간 {}분".format(hours, minutes) if hours else "{}분".format(minutes)


def main():
    ap = argparse.ArgumentParser(description="작업 시간·토큰 사용량 집계")
    ap.add_argument("--workspace", help="워크스페이스 루트 (생략하면 현재 폴더에서 찾음)")
    ap.add_argument("--session", help="세션 ID (생략하면 사용 기록의 마지막 draft 호출)")
    ap.add_argument("--since", help="집계 시작 시각 ISO 형식 (생략하면 사용 기록의 마지막 draft 호출 시각)")
    args = ap.parse_args()

    session, since, basis = args.session, parse_time(args.since), "지정한 시각"
    if args.since and since is None:
        sys.stderr.write("--since 값을 시각으로 읽지 못했습니다: {}\n".format(args.since))
        sys.exit(2)
    if session is None or since is None:
        workspace = find_workspace(args.workspace)
        logged_session, logged_since = (None, None)
        if workspace is not None:
            logged_session, logged_since = last_invocation(workspace / LOG_RELPATH)
        if session is None:
            session = logged_session
        if since is None and logged_since is not None and session == logged_session:
            since, basis = logged_since, "사용 기록의 마지막 draft 호출"
    if not session:
        sys.stderr.write("집계할 세션을 찾지 못했습니다. 사용 기록(governance/usage_log.jsonl)에 draft 호출이 없으면 --session으로 지정하세요.\n")
        sys.exit(2)

    claude_dir = os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home() / ".claude")
    transcript = find_transcript(claude_dir, session)
    if transcript is None:
        sys.stderr.write("세션 기록 파일을 찾지 못했습니다 (세션 {}).\n".format(session))
        sys.exit(2)

    main_usage, agents = collect(transcript, since)
    if since is None:
        since, basis = main_usage["first"], "세션 시작(요청 시각을 찾지 못함)"
    end = main_usage["last"]
    if since is None or end is None:
        sys.stderr.write("집계 구간에 기록이 없습니다.\n")
        sys.exit(2)

    stamp = "%Y-%m-%d %H:%M"
    print("작업 시간: {} ~ {} ({}) — 시작 기준: {}".format(
        since.astimezone().strftime(stamp), end.astimezone().strftime(stamp),
        duration_text((end - since).total_seconds()), basis))
    print("  승인 게이트에서 답을 기다린 시간이 들어 있다.")
    print("")
    print("토큰 사용량 (합계 = 입력 + 캐시 생성 + 출력, 캐시 읽기는 별도)")
    print("| 구분 | 응답 수 | 입력 | 캐시 생성 | 출력 | 합계 | 캐시 읽기(별도) |")
    print("|------|---------|------|-----------|------|------|-----------------|")
    print(row("메인", main_usage))
    sub_total = {"responses": 0, **{k: 0 for k in FIELDS}}
    for name in sorted(agents):
        print(row("서브: {} ×{}".format(name, agents[name]["count"]) if agents[name]["count"] else "서브: " + name, agents[name]))
        sub_total = add(sub_total, agents[name])
    if agents:
        print(row("서브에이전트 소계", sub_total))
    print(row("전체", add(main_usage, sub_total)))


if __name__ == "__main__":
    main()
