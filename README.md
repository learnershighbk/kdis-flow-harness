# KDIS Flow Harness

대학 기획·행정 조직이 국내외 대학 사례를 웹과 내부 아카이브에서 조사·체계화하고, 기관 특수성을 반영한 기획보고서를 작성하도록 돕는 **Claude Code 전용** 경량 에이전트 하네스 플러그인입니다.

- 실행 환경: Claude Code CLI, Claude Desktop App의 Code 탭
- 설계 기준: [ARCHITECTURE.md](ARCHITECTURE.md)

## 무엇이 들어 있나

| 구분 | 이름 | 하는 일 | 호출 |
|------|------|---------|------|
| 스킬 | `init` | 업무 폴더에 맥락·거버넌스·산출물 초기 구조 생성 (기존 파일은 덮어쓰지 않음) | 사용자 직접 |
| 스킬 | `draft` | 사례 조사 계획 수립 → 수집 → 기획보고서 집필 → 백지상태 검토 | 직접 또는 요청에 따라 자동 |
| 스킬 | `ingest` | 연수 자료집·발표자료·보고서를 경량 마크다운으로 바꿔 `archive/`에 등록 | 사용자 요청 시 |
| 스킬 | `retro` | 실무자 교정 사항을 분석해 수칙·검토 기준·훅 변경을 제안하고 승인분만 반영 | 사용자 직접 |
| 스킬 | `html` | 검증된 보고서를 요약 카드·비교 탭·접이식 출처가 있는 단일 HTML로 변환 | 사용자 직접 |
| 스킬 | `docx` | 검증된 보고서를 개조식(□ → ㅇ → - → ·)·세로 A4 워드 문서로 변환 | 사용자 직접 |
| 서브에이전트 | `source-extractor` | 긴 원문을 독립 컨텍스트에서 읽고 500토큰 이내 근거만 반환 | 스킬이 호출 |
| 서브에이전트 | `critic-evaluator` | 작성 과정을 모르는 상태에서 보고서를 교무위원 관점으로 반박 검토 (읽기 전용) | 스킬이 호출 |
| 훅 | `check_query_leak.py` | 웹 검색어·URL에 내부 미공개 명칭이 들어가면 실행 차단 | 자동 |

**플러그인에는 범용 엔진만 들어 있습니다.** 기관 프로필, 내부 현안, 아카이브, 보고서, 회고로 쌓인 수칙은 모두 사용자의 업무 폴더(워크스페이스)에 저장되며 이 저장소로 올라오지 않습니다.

## 준비물

- Claude Code (CLI 또는 Desktop App)
- **Python 3.8 이상**이 `python` 명령으로 실행되어야 합니다 (보안 훅이 `python`으로 호출됩니다).
  - Windows에서 확인: PowerShell에서 `python --version`
  - `py`만 되고 `python`이 안 되면 Python 설치 프로그램에서 "Add python.exe to PATH"를 켜고 다시 설치하세요.
- 선택: `python-docx` (워드 변환), `markitdown` (자료 변환). 필요할 때 Claude가 설치 여부를 묻습니다.

## 설치

아래 `OWNER`는 이 저장소를 올린 GitHub 계정(또는 조직) 이름으로 바꿉니다.

### Claude Code CLI

Claude Code 안에서:

```
/plugin marketplace add OWNER/kdis-flow-harness
/plugin install kdis-flow-harness@kdis-flow-harness
```

설치 뒤 Claude Code를 다시 시작합니다. 스킬은 `/kdis-flow-harness:init`처럼 플러그인 이름을 앞에 붙여 부릅니다.

### Claude Desktop App (Code 탭)

1. Code 탭에서 `+` → **Plugins** → **Marketplaces**를 엽니다.
2. 마켓플레이스 추가에 `OWNER/kdis-flow-harness`를 입력합니다.
3. 목록에서 `kdis-flow-harness`를 찾아 설치합니다.

### 자동 업데이트 켜기 (권장)

외부 GitHub 마켓플레이스는 기본적으로 자동 업데이트가 꺼져 있습니다. 엔진이 개선될 때마다 받으려면 켜 두세요.

- CLI: `/plugin` → **Marketplaces** → `kdis-flow-harness` 선택 → **Enable auto-update**
- Desktop App: Plugins → Marketplaces에서 `kdis-flow-harness`의 **Enable auto-update**

플러그인이 업데이트되어도 **워크스페이스의 기관 지식은 그대로 유지됩니다** (플러그인 캐시와 업무 폴더가 분리되어 있기 때문입니다).

## 처음 시작하기

1. **업무 폴더 만들기:** 플러그인 저장소와 다른 위치에 폴더를 만듭니다. 예: `Documents\kdis-flow-workspace`
2. 그 폴더에서 Claude Code를 엽니다 (CLI는 그 폴더에서 `claude` 실행, Desktop App은 폴더 선택).
3. **초기화:** `/kdis-flow-harness:init`
4. **기관 맥락 채우기:** 아래 파일의 `[확인 필요]` 칸을 최신 공식 자료로 채웁니다. 채우지 않은 칸은 Claude가 추정하지 않고 "확인 불가"로 남깁니다.
   - `context/profile.md` — 학위과정, 학생 구성
   - `context/constraints.md` — 팀 단독 시행 / 위원회 심의 / 학칙 개정의 경계
   - `context/glossary.md` — 한·영 용어
5. **민감어 등록:** `governance/sensitive_terms.json`의 `(예시)` 항목을 지우고, 웹 검색에 나가면 안 되는 내부 사업명·안건명을 넣습니다.
6. **자료 넣기:** 내부 현안 문서는 `context/issues/`에 두고 `INDEX.md`에 한 줄 등록합니다. 외부 연수·발표 자료는 `/kdis-flow-harness:ingest <파일 경로>`로 넣습니다.

## 일하는 흐름

```
/kdis-flow-harness:draft 해외 대학원의 생성형 AI 평가 정책 벤치마킹
   ├─ 과업 무게 판정 (경량 브리프 / 표준 기획서 / 심층 개편안)
   ├─ [승인 게이트 1] 조사 범위·비교 기준 확인
   ├─ 사례 수집 (source-extractor) → reports/YYYYMMDD_주제/sources/
   ├─ [승인 게이트 2] 비교 매트릭스·제언 방향 확인
   ├─ report.md 집필 (① 현황 → ② 사례 비교 → ③ 기관 여건 대조 → ④ 실행 방안 이원화)
   └─ critic-evaluator 검토 → evaluation.md (최대 2회 수정)

/kdis-flow-harness:html    → report.html (공유·열람용)
/kdis-flow-harness:docx    → report.docx (결재·안건용)
/kdis-flow-harness:retro   → 보고서를 고치거나 반려했을 때, 다음에 같은 교정이 필요 없도록 장치 제안
```

## 워크스페이스 구조

```
kdis-flow-workspace/
├── .claude/settings.json        # 회고 승인 후 추가되는 로컬 훅
├── INDEX.md                     # 현안·아카이브·보고서 색인 (상태: 검토중/시행확정/폐기)
├── context/                     # 상시 참조 맥락 + issues/ 내부 현안
├── archive/                     # ingest로 등록한 외부 자료
├── governance/                  # lessons.md, rubric.md, sensitive_terms.json, retro_log.md
└── reports/YYYYMMDD_주제/       # plan.md, sources/, report.md, evaluation.md (+ html, docx)
```

## 보안 훅 동작

- `WebSearch`·`WebFetch` 직전에 검색어와 URL(인코딩 해제 포함)을 `governance/sensitive_terms.json`과 대조합니다. 띄어쓰기·대소문자 차이도 잡습니다.
- 걸리면 실행을 막고, Claude에게 일반화된 학술·정책 키워드로 다시 검색하라고 안내합니다.
- `KDI`, `KDIS` 같은 공개 기관명은 `allowlist`에 있어 막지 않습니다.
- `sensitive_terms.json`이 없으면 검사하지 않습니다. **파일 형식이 깨져 있으면 안전을 위해 모든 웹 요청을 막습니다** — 이때는 JSON 형식을 고쳐 주세요.

## 문제 해결

| 증상 | 확인할 것 |
|------|-----------|
| 웹 검색이 전부 막힘 | `governance/sensitive_terms.json`이 올바른 JSON인지, 정규식(`patterns`)에 오류가 없는지 |
| 훅이 아예 동작하지 않음 | PowerShell에서 `python --version`이 되는지 |
| 스킬이 목록에 없음 | 설치 후 Claude Code를 다시 시작했는지, `/plugin`에서 활성화되어 있는지 |
| 한글이 깨짐 | 워크스페이스 파일이 UTF-8로 저장되어 있는지 |

## 라이선스

MIT
