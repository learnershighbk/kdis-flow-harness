---
name: init
description: KDIS Flow Harness 로컬 워크스페이스 초기화. 현재 작업 폴더(또는 지정한 경로)에 3계층 맥락(context/, INDEX.md, archive/)·자료 투입함(inbox/)·거버넌스(governance/)·산출물(reports/) 초기 구조를 만든다. 이미 있는 파일은 절대 덮어쓰지 않고 누락된 폴더·파일만 채운다. 사용자가 /kdis-flow-harness:init 으로 명시적으로 실행할 때만 쓴다.
argument-hint: "[워크스페이스 경로 (생략 시 현재 작업 폴더)]"
disable-model-invocation: true
---

# init — 로컬 워크스페이스 초기화

## 역할 경계

- 이 스킬은 **관리용 스킬**이다. 사용자가 `/kdis-flow-harness:init`을 직접 실행했을 때만 수행한다. 다른 스킬(`draft` 등) 진행 중에 워크스페이스가 없다는 것을 발견해도 임의로 실행하지 말고, 사용자에게 이 명령을 안내만 한다.
- 이 스킬은 **빈 골격과 템플릿만** 만든다. 기관 정보를 웹에서 찾아 채우거나 추정해 써 넣지 않는다. `[확인 필요]` 칸은 실무자가 채운다.
- 플러그인 저장소(엔진)와 기관 지식(워크스페이스)은 물리적으로 분리한다 (ARCHITECTURE.md 원칙 1).

## 1. 대상 경로 결정

1. 인자(`$ARGUMENTS`)가 있으면 그 경로를, 없으면 현재 작업 폴더를 대상으로 한다.
2. **플러그인 저장소 안에서 실행 금지:** 대상 경로에 `.claude-plugin/plugin.json`이 있고 그 `name`이 `kdis-flow-harness`이면 중단한다. 사용자에게 "플러그인 저장소에는 기관 지식을 둘 수 없습니다. 별도의 업무 폴더(예: `kdis-flow-workspace/`)에서 다시 실행해 주세요."라고 안내한다.
3. 대상 경로가 존재하지 않으면 만들기 전에 사용자에게 경로를 한 번 확인받는다.
4. 경로에 한글·공백이 포함될 수 있다. 셸 명령을 쓸 때는 경로를 항상 큰따옴표로 감싼다.

## 2. 템플릿 위치

템플릿은 플러그인 루트의 `templates/`에 있다.

- 1순위: `${CLAUDE_PLUGIN_ROOT}/templates/`
- 2순위: 이 스킬이 로드될 때 안내되는 스킬 기본 경로(`skills/init/`)에서 두 단계 위의 `templates/`

템플릿 폴더를 찾지 못하면 빈 파일을 만들지 말고 중단한 뒤, 플러그인 재설치를 안내한다.

## 3. 생성할 구조

| 대상 (워크스페이스 기준) | 종류 | 원본 템플릿 |
|---|---|---|
| `README.md` | 파일 | `README.template.md` (업무 폴더 안내문) |
| `INDEX.md` | 파일 | `INDEX.template.md` |
| `context/profile.md` | 파일 | `profile.template.md` |
| `context/constraints.md` | 파일 | `constraints.template.md` |
| `context/glossary.md` | 파일 | `glossary.template.md` |
| `context/issues/` | 폴더 | — |
| `inbox/` | 폴더 | — (사람이 원본 자료를 복사해 넣는 곳) |
| `inbox/_보류/` | 폴더 | — (판별이 애매한 자료가 답을 기다리는 곳) |
| `archive/` | 폴더 | — |
| `archive/originals/` | 폴더 | — (변환이 끝난 원본 보관) |
| `governance/lessons.md` | 파일 | `lessons.template.md` |
| `governance/rubric.md` | 파일 | `rubric.template.md` |
| `governance/sensitive_terms.json` | 파일 | `sensitive_terms.template.json` |
| `governance/plugin_proposals.md` | 파일 | `plugin_proposals.template.md` |
| `governance/context_changelog.md` | 파일 | `context_changelog.template.md` |
| `reports/` | 폴더 | — |
| `.claude/settings.json` | 파일 | 내용 `{}` (회고 승인 후 로컬 검증 훅이 추가되는 자리) |

`governance/retro_log.md`(첫 회고 때 `retro`가 생성)와 `governance/usage_log.jsonl`(사용 기록 훅이 생성)은 여기서 만들지 않는다.

**이전 버전으로 초기화한 워크스페이스:** 이 스킬을 다시 실행하면 위 표에서 빠진 폴더·파일만 추가된다. 기존 `INDEX.md`에 `다음 검토일` 칸이 없어도 고치지 않는다(칸이 없으면 기준일 + 1년으로 계산된다). 새 템플릿의 내용을 기존 파일에 옮기는 일은 사람이 한다.

## 4. 멱등성 규칙 (반드시 지킨다)

1. **먼저 전부 점검하고, 그다음에 만든다.** 위 표의 항목마다 존재 여부를 확인해 `이미 있음` / `새로 만들 것` 목록을 만든다.
2. **이미 있는 파일은 읽지도, 고치지도, 덮어쓰지도 않는다.** 내용이 비어 있거나 템플릿과 달라도 그대로 둔다.
3. 파일은 템플릿을 Read로 읽어 Write로 새 경로에 쓴다(UTF-8 유지). 셸로 만들 때 `New-Item -Force`, `>` 리다이렉션, `Copy-Item -Force`처럼 기존 파일을 비우거나 덮어쓸 수 있는 명령은 쓰지 않는다.
4. 폴더는 없을 때만 만든다. 이미 있는 폴더 안의 파일은 건드리지 않는다.
5. 템플릿의 `기준일: YYYY-MM-DD`, `마지막 갱신: YYYY-MM-DD` 등 날짜 자리표시자는 **그대로 둔다.** 실무자가 내용을 확인하고 채울 때 날짜를 넣는다.
6. 도중에 오류가 나면 이미 만든 항목을 되돌리지 말고 멈춘 뒤, 만든 것과 못 만든 것을 보고한다. 다시 실행하면 누락분만 채워진다.

## 5. 환경 점검

구조를 만든 뒤(또는 변경이 없을 때도) 아래 네 가지를 확인해 완료 보고에 표시한다. **점검만 하고 설치는 하지 않는다.** 설치 명령을 대신 실행하거나 설치를 권하며 진행을 멈추지 않는다. 없는 항목은 안내 문구만 보여 준다.

| 점검 | 확인 방법 | 없을 때 안내 문구 |
|---|---|---|
| Python | `python --version` | 설치할 때 `Add Python to PATH`를 선택하세요. Windows에서 Microsoft Store 창이 뜨면 설정 > 앱 > 고급 앱 설정 > "앱 실행 별칭"에서 `python.exe`를 끄세요. |
| `markitdown` | `python -c "import markitdown"` | PDF·워드·발표자료를 정리할 때(`ingest`) 설치 동의를 묻습니다. 지금 설치하지 않아도 됩니다. 직접 설치할 때는 `python -m pip install "markitdown[pdf,docx,pptx]"`처럼 형식별 옵션을 붙이세요(옵션 없이 설치하면 PDF 등이 변환되지 않습니다). |
| `python-docx` | `python -c "import docx"` | 워드 변환(`docx`)을 쓸 때 `pip install python-docx`로 설치하세요. |
| Node.js 20 이상 | `node --version` | HWP 읽기와 HWPX 변환(`hwpx`)은 Node.js 20 이상을 설치한 뒤 사용할 수 있습니다. |

- 명령은 하나씩 따로 실행한다. 한 항목이 실패해도 나머지를 계속 점검한다.
- Python이 없으면 `markitdown`·`python-docx`는 "확인 불가 (Python 없음)"로 표시한다.
- Windows에서 `python --version`이 아무것도 출력하지 않거나 Store 안내만 나오면 "없음"으로 본다.
- Node.js는 버전 숫자의 주 버전이 20 미만이면 "버전 낮음 (현재 vXX)"으로 표시하고 같은 안내 문구를 붙인다.

## 6. 완료 보고

다음 형식으로 짧게 보고한다.

```
워크스페이스: <절대 경로>

새로 만든 항목 (n개)
- ...

이미 있어서 그대로 둔 항목 (n개)
- ...

환경 점검 (점검만 했고 설치는 하지 않았습니다)
- Python: 있음 (3.x.x) / 없음 → <안내 문구>
- markitdown: 있음 / 없음 → <안내 문구>
- python-docx: 있음 / 없음 → <안내 문구>
- Node.js: 있음 (v2x.x.x) / 없음 또는 버전 낮음 → <안내 문구>

다음 할 일
1. context/profile.md, context/constraints.md 의 [확인 필요] 칸을 최신 공식 자료로 채우기
2. governance/sensitive_terms.json 에 웹 검색에 나가면 안 되는 내부 사업명·안건명 등록 (예시 항목 삭제)
3. 가진 자료(내부 현안 문서, 외부 연수·발표 자료)를 inbox/ 에 복사해 넣기 — 다음 세션을 시작하면 정리할지 묻습니다
4. 준비되면 /kdis-flow-harness:draft 로 첫 조사 시작
```

이미 모든 항목이 있으면 "변경 없음 — 워크스페이스가 이미 초기화되어 있습니다."라고 보고하고, 그 아래에 환경 점검 결과만 덧붙인다.
