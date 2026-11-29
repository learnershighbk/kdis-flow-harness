# KDIS Flow Harness

대학 기획·행정 조직이 국내외 대학 사례를 웹과 내부 아카이브에서 조사·체계화하고, 기관 특수성을 반영한 기획보고서를 작성하도록 돕는 **Claude Code 전용** 경량 에이전트 하네스 플러그인입니다.

- 실행 환경: Claude Code CLI, Claude Desktop App의 Code 탭
- 설계 기준: [ARCHITECTURE.md](ARCHITECTURE.md) (원칙·폴더 구조) · [세부 규격](docs/SPEC.md) · [로드맵·남은 과제](docs/ROADMAP.md) · [변경 이력](docs/CHANGELOG.md)

## 무엇이 들어 있나

| 구분 | 이름 | 하는 일 | 호출 |
|------|------|---------|------|
| 스킬 | `init` | 업무 폴더에 맥락·자료 투입함·거버넌스·산출물 초기 구조 생성 (기존 파일은 덮어쓰지 않음) | 사용자 직접 |
| 스킬 | `draft` | 사례 조사 계획 수립 → 수집 → 기획보고서 집필 → 백지상태 검토 → 조사 결과 승격 | 직접 또는 요청에 따라 자동 |
| 스킬 | `ingest` | 자료를 경량 마크다운으로 바꿔 등록. 인자 없이 실행하면 `inbox/` 자료를 종류별로 분류·등록 | 사용자 요청 시 |
| 스킬 | `retro` | 실무자 교정 사항을 분석해 수칙·검토 기준·훅 변경을 제안하고 승인분만 반영. 플러그인 변경 제안, 노후 자료 정리 | 사용자 직접 |
| 스킬 | `html` | 검증된 보고서를 요약 카드·비교 탭·접이식 출처가 있는 단일 HTML로 변환 | 사용자 직접 |
| 스킬 | `docx` | 검증된 보고서를 개조식(□ → ㅇ → - → ·)·세로 A4 워드 문서로 변환 | 사용자 직접 |
| 스킬 | `hwpx` | 검증된 보고서를 개조식 한글 문서(HWPX)로 변환. 한컴오피스 없이 생성 | 사용자 직접 |
| 서브에이전트 | `source-extractor` | 긴 원문을 독립 컨텍스트에서 읽고 800토큰 이내 근거만 반환 | 스킬이 호출 |
| 서브에이전트 | `critic-evaluator` | 작성 과정을 모르는 상태에서 보고서를 교무위원 관점으로 반박 검토 (읽기 전용) | 스킬이 호출 |
| 훅 | `check_query_leak.py` | 웹 검색어·URL에 내부 미공개 명칭이 들어가면 실행 차단 | 자동 |
| 훅 | `session_start.py` | 세션을 시작할 때 새 자료·확인 대기·노후 문서 건수를 알림 | 자동 |
| 훅 | `log_usage.py` | 스킬·에이전트 호출 이름과 시각을 기록 (회고의 판단 근거) | 자동 |

**플러그인에는 범용 엔진만 들어 있습니다.** 기관 프로필, 내부 현안, 아카이브, 보고서, 회고로 쌓인 수칙은 모두 사용자의 업무 폴더(워크스페이스)에 저장되며 이 저장소로 올라오지 않습니다.

## 준비물

- Claude Code (CLI 또는 Desktop App)
- **Python 3.8 이상**이 `python` 명령으로 실행되어야 합니다 (훅이 `python`으로 호출됩니다).
  - Windows에서 확인: PowerShell에서 `python --version`
  - `py`만 되고 `python`이 안 되면 Python 설치 프로그램에서 "Add python.exe to PATH"를 켜고 다시 설치하세요.
- 선택: `python-docx` (워드 변환), `markitdown` (자료 변환). 필요할 때 Claude가 설치 여부를 묻습니다.
- 선택: **Node.js 20 이상** (한글 HWP·HWPX 읽기, HWPX 문서 만들기). 한컴오피스는 없어도 됩니다. 처음 변환할 때 변환 도구 [`kordoc`](https://github.com/chrisryugj/kordoc)(플러그인이 정한 버전)을 내려받아도 되는지 Claude가 한 번 묻습니다. Node.js가 없으면 한글 파일은 PDF로 저장해서 넣어야 합니다. 변환 명령을 실행할 때 허용 여부를 묻는 창이 뜨거나, 권한 설정에 따라 실행이 거부될 수 있습니다. 거부되면 그 파일은 `inbox/`에 그대로 남으니 PDF로 저장해서 다시 넣으면 됩니다.

## 설치

### Claude Code CLI

Claude Code 안에서:

```
/plugin marketplace add learnershighbk/kdis-flow-harness-v3
/plugin install kdis-flow-harness@kdis-flow-harness-v3
```

설치 뒤 Claude Code를 다시 시작합니다. 스킬은 `/kdis-flow-harness:init`처럼 플러그인 이름을 앞에 붙여 부릅니다.

### Claude Desktop App (Code 탭)

1. Code 탭에서 `+` → **Plugins** → **Marketplaces**를 엽니다.
2. 마켓플레이스 추가에 `learnershighbk/kdis-flow-harness-v3`를 입력합니다.
3. 목록에서 `kdis-flow-harness`를 찾아 설치합니다.

### 자동 업데이트 켜기 (권장)

외부 GitHub 마켓플레이스는 기본적으로 자동 업데이트가 꺼져 있습니다. 엔진이 개선될 때마다 받으려면 켜 두세요.

- CLI: `/plugin` → **Marketplaces** → `kdis-flow-harness-v3` 선택 → **Enable auto-update**
- Desktop App: Plugins → Marketplaces에서 `kdis-flow-harness-v3`의 **Enable auto-update**

플러그인이 업데이트되어도 **워크스페이스의 기관 지식은 그대로 유지됩니다** (플러그인 캐시와 업무 폴더가 분리되어 있기 때문입니다).

### 이전 버전에서 올라온 경우

업무 폴더에서 `/kdis-flow-harness:init`을 한 번 더 실행하세요. `inbox/` 같은 새 폴더와 파일만 추가되고, 이미 있는 파일은 건드리지 않습니다. 기존 `INDEX.md`에 `다음 검토일` 칸이 없어도 그대로 쓸 수 있습니다(기준일 + 1년으로 계산합니다).

## 처음 시작하기

1. **업무 폴더 만들기:** 플러그인 저장소와 다른 위치에 폴더를 만듭니다. 예: `Documents\kdis-flow-workspace`
2. 그 폴더에서 Claude Code를 엽니다 (CLI는 그 폴더에서 `claude` 실행, Desktop App은 폴더 선택).
3. **초기화:** `/kdis-flow-harness:init`
4. **기관 맥락 채우기:** 아래 파일의 `[확인 필요]` 칸을 최신 공식 자료로 채웁니다. 채우지 않은 칸은 Claude가 추정하지 않고 "확인 불가"로 남깁니다. 관련 문서를 `inbox/`에 넣으면 Claude가 찾아 채운 뒤 확인을 요청합니다(아래 "자료 넣기").
   - `context/profile.md` — 학위과정, 학생 구성
   - `context/constraints.md` — 팀 단독 시행 / 위원회 심의 / 학칙 개정의 경계
   - `context/glossary.md` — 한·영 용어
5. **민감어 등록:** `governance/sensitive_terms.json`의 `(예시)` 항목을 지우고, 웹 검색에 나가면 안 되는 내부 사업명·안건명을 넣습니다.
6. **자료 넣기:** 가진 자료를 `inbox/` 폴더에 복사합니다.

## 자료 넣기 — `inbox/`에 복사만 하면 됩니다

1. 원본 파일(PDF, PPTX, DOCX, HWP)을 `inbox/`에 복사합니다. 내부 현안 문서와 외부 연수·발표 자료를 구분하지 않고 넣어도 됩니다.
2. 다음에 그 폴더에서 Claude Code를 시작하면 "새 자료 N건, 정리할까요?"라고 묻습니다. "정리해"라고 답하거나 `/kdis-flow-harness:ingest`를 인자 없이 실행합니다.
3. Claude가 파일마다 종류를 판별해 배정합니다.

| 판별 결과 | 가는 곳 | 사람이 할 일 |
|-----------|---------|--------------|
| 외부 사례·연수·발표 자료 | `archive/` | 결과 보고 확인 |
| 내부 현안 문서 | `context/issues/` (상태 `검토중`, 비공개) | 결과 보고 확인 |
| 기관 기본 정보 | `context/` 문서에 반영 | 항목마다 **확인 / 수정 / 되돌리기** 답하기 |
| 종류나 공개 여부가 애매함 | `inbox/_보류/` | 질문에 답하기 |

- 변환이 끝난 원본은 `archive/originals/`로 옮겨 보관합니다.
- **기관 기본 정보는 자동으로 반영된 뒤 확인을 요청합니다.** 반영된 문장 끝에는 `〔자동 반영·확인 대기 · 출처 · 반영일〕` 표시가 붙고, 바뀐 이력은 `governance/context_changelog.md`에 남습니다. 확인하면 표시가 지워집니다. 이미 사람이 확인한 값은 자동으로 덮어쓰지 않고, 새 자료와 다르면 어느 쪽을 쓸지 묻습니다.
- 확인하지 않은 값도 보고서에 쓸 수 있지만, 그 문장에는 "(자동 반영, 미확인)"이 붙습니다.
- 변환은 이 PC 안에서만 합니다. 문서 내용을 외부 변환 서비스로 보내지 않습니다.
- 파일 하나만 바로 등록하려면 `/kdis-flow-harness:ingest <파일 경로>`를 씁니다. 이 경우 원본은 옮기지 않습니다.

## 일하는 흐름

```
/kdis-flow-harness:draft 해외 대학원의 생성형 AI 평가 정책 벤치마킹
   ├─ 과업 무게 판정 (경량 브리프 / 표준 기획서 / 심층 개편안)
   ├─ 요청 산출물 판정 — 규정·지침 개정(안)을 요청하면 신구대비표를 산출물에 넣음
   ├─ 인용할 내부 문서의 검토일 확인 — 지났으면 "폐기 / 시행됐어 / 아직 유효"를 물음
   ├─ [승인 게이트 1] 조사 범위·비교 기준 확인
   ├─ 사례 수집 (source-extractor) → reports/YYYYMMDD_주제/sources/
   ├─ [승인 게이트 2] 비교 매트릭스·제언 방향 확인
   ├─ report.md 집필 (① 현황 → ② 사례 비교 → ③ 기관 여건 대조 → ④ 실행 방안 이원화, 요청하면 ⑤ 개정(안) 신구대비표)
   ├─ critic-evaluator 검토 → evaluation.md (최대 2회 수정)
   └─ 검토를 통과하면 승격 제안 — 사례는 archive/, 신규 기획안은 context/issues/ (항목별 Y/N)

/kdis-flow-harness:html    → report.html (공유·열람용)
/kdis-flow-harness:docx    → report.docx (결재·안건용)
/kdis-flow-harness:hwpx    → report.hwpx (한글 문서, 한글에서 열어 최종 확인)
/kdis-flow-harness:retro   → 보고서를 고치거나 반려했을 때, 다음에 같은 교정이 필요 없도록 장치 제안
```

경량 브리프는 승인 게이트 없이 한 번에 끝나며 A4 1~2쪽 분량을 지킵니다.

## 지식을 최신으로 유지하기

- **검토일:** 문서마다 `다음 검토일`(기본은 기준일 + 1년)이 있습니다. 이 날짜가 지난 문서를 보고서에 인용하려 하면 Claude가 먼저 묻습니다. "폐기해", "시행됐어", "아직 유효" 가운데 하나로 답하면 됩니다.
- **폐기는 삭제가 아닙니다.** 상태만 `폐기`로 바뀌고 인용 대상에서 빠집니다. 파일은 그대로 남습니다.
- **한마디 답은 화면에 보여 준 그 문서에만 적용됩니다.** 여러 건을 한꺼번에 처리하려면 목록을 본 뒤 "모두 폐기"처럼 답합니다.
- **모순 후보:** 서로 어긋나 보이는 문서가 있으면 양쪽 문장을 인용해 후보로 알려 줍니다. 이것은 Claude의 판단이라 놓치거나 틀릴 수 있습니다. 후보가 없다고 해서 모순이 없다는 뜻은 아닙니다.
- 쌓인 노후 자료와 확인 대기 항목을 한꺼번에 정리하려면 `/kdis-flow-harness:retro`를 실행하고 "자료 정리만 해 줘"라고 하면 됩니다.

## 플러그인을 바꾸고 싶을 때

스킬·에이전트는 작업 중에 새로 만들지 않습니다. 팀 전체가 같은 엔진을 쓰고, 바뀐 내용을 추적하고, 배포 전에 검증하기 위해서입니다.

1. `retro`가 사용 기록과 교정 내용을 보고 변경을 제안합니다. 승인한 제안은 `governance/plugin_proposals.md`에 적힙니다.
2. **이 파일은 내 PC에만 있습니다.** 해당 내용을 저장소 관리자에게 전달해 주세요(GitHub 이슈나 메신저). 전달한 항목에는 `전달일`을 적어 둡니다.
3. 관리자가 검토해 저장소에 반영하고 버전을 올리면, 자동 업데이트로 모두에게 배포됩니다.

검증 훅은 예외입니다. 회고에서 승인하면 내 업무 폴더에 바로 설치되고, 다른 팀원에게도 필요한 훅이면 "훅 승격" 제안으로 함께 적힙니다. 내부 사업명 같은 기관 고유 값은 제안서에 적지 않습니다.

## 워크스페이스 구조

```
kdis-flow-workspace/
├── .claude/settings.json        # 회고 승인 후 추가되는 로컬 훅
├── INDEX.md                     # 현안·아카이브·보고서 색인 (상태: 검토중/시행확정/폐기, 다음 검토일)
├── inbox/                       # 원본 자료를 복사해 넣는 곳 (_보류/ = 답을 기다리는 자료)
├── context/                     # 상시 참조 맥락 + issues/ 내부 현안
├── archive/                     # 등록한 외부 자료 (originals/ = 변환이 끝난 원본)
├── governance/                  # lessons.md, rubric.md, sensitive_terms.json, retro_log.md,
│                                # plugin_proposals.md, context_changelog.md, usage_log.jsonl
└── reports/YYYYMMDD_주제/       # plan.md, sources/, report.md, evaluation.md (+ gaps.md, html, docx, hwpx)
```

## 훅 동작

**보안 훅 (`check_query_leak.py`)**
- `WebSearch`·`WebFetch` 직전에 검색어와 URL(인코딩 해제 포함)을 `governance/sensitive_terms.json`과 대조합니다. 띄어쓰기·대소문자 차이도 잡습니다.
- 걸리면 실행을 막고, Claude에게 일반화된 학술·정책 키워드로 다시 검색하라고 안내합니다.
- `KDI`, `KDIS` 같은 공개 기관명은 `allowlist`에 있어 막지 않습니다.
- `sensitive_terms.json`이 없으면 검사하지 않습니다. **파일 형식이 깨져 있으면 안전을 위해 모든 웹 요청을 막습니다** — 이때는 JSON 형식을 고쳐 주세요.

**세션 시작 알림 (`session_start.py`)**
- 업무 폴더에서 세션을 시작하면 `inbox/` 새 자료, `_보류/` 자료, 확인 대기 항목, 검토일이 지난 문서의 건수를 셉니다. 하나라도 있을 때만 한 번 알립니다.
- 건수만 셉니다. 파일을 열어 분류하거나 옮기지 않습니다.

**사용 기록 (`log_usage.py`)**
- 업무 폴더 안에서 스킬·에이전트가 호출되면 `governance/usage_log.jsonl`에 이름, 시각, 세션 ID를 한 줄 남깁니다. **입력한 문장, 검색어, 파일 내용은 기록하지 않습니다.**
- 이 기록은 내 PC에만 있으며, 회고에서 스킬·에이전트의 추가·삭제를 판단하는 데 씁니다. 필요 없으면 파일을 지워도 됩니다.

세 훅 모두 업무 폴더(`INDEX.md`와 `governance/`가 있는 폴더)가 아닌 곳에서는 아무것도 하지 않습니다.

## 문제 해결

| 증상 | 확인할 것 |
|------|-----------|
| 웹 검색이 전부 막힘 | `governance/sensitive_terms.json`이 올바른 JSON인지, 정규식(`patterns`)에 오류가 없는지 |
| 훅이 아예 동작하지 않음 | PowerShell에서 `python --version`이 되는지 |
| 세션 시작 알림이 안 뜸 | `inbox/` 폴더가 있는지(없으면 `init` 재실행), 업무 폴더에서 세션을 열었는지 |
| 스킬이 목록에 없음 | 설치 후 Claude Code를 다시 시작했는지, `/plugin`에서 활성화되어 있는지 |
| 한글이 깨짐 | 워크스페이스 파일이 UTF-8로 저장되어 있는지 |

## 개발자용

훅 단독 시험은 저장소 루트에서 실행합니다.

```
python -m unittest discover -s tests -v
```

## 라이선스

MIT
