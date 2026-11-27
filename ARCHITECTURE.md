# KDIS Flow Harness — Architecture & Implementation Specification (SSOT)

## 1. 프로젝트 개요 및 실행 환경
- **플러그인 명칭:** KDIS Flow Harness (`kdis-flow-harness`)
- **개발 환경:** Claude Code (Windows 데스크톱앱 환경, 경로 내 한글 포함 환경 대응 필수)
- **실행 타겟 런타임:** **Claude Code 전용** (Claude Code CLI 및 Claude Desktop App 내 Code 탭 겸용)
- **목적:** KDI대학원 교육혁신팀 등 대학 기획·행정 조직에서 국내외 대학 사례를 웹 및 내부 아카이브에서 조사·체계화하고, 기관 특수성을 정밀 반영하여 고품질 기획보고서를 작성하는 경량 에이전트 하네스 플러그인.

---

## 2. 핵심 설계 철학 (6대 불변 원칙)

### 원칙 1. 플러그인 엔진(GitHub)과 기관 지식(Local Workspace)의 물리적 분리
- Claude Code 플러그인 업데이트 시 `~/.claude/plugins/cache/` 디렉터리가 덮어써지는 특성 및 공공기관 보안 요건을 고려하여, **플러그인 저장소(`kdis-flow-harness/`)에는 범용 실행 엔진(스킬·서브에이전트·기본 보안 훅·빈 템플릿)만 포함**한다.
- 기관 프로필, 내부 정책 현안, 연수·사례 아카이브, 산출물, 회고로 축적된 수칙 및 루브릭은 모두 사용자가 작업 중인 **로컬 실행 디렉터리(`cwd`, 예: `kdis-flow-workspace/`)**에 저장·관리한다.

### 원칙 2. 모델의 절차적 자율성 보장 vs. 사람의 지식 무결성 관리
- 사전에 고정된 다단계 파이프라인을 모든 요청에 획일적으로 강제하지 않는다.
- 코어 집필 스킬(`draft`)은 **최종 목표, 가용 도구(격리 발췌·적대적 검토 서브에이전트), 필수 품질 불변 조건, 핵심 인간 승인 분기점**만 정의한다. 모델은 요청의 무게(1~2쪽 긴급 브리프 vs 표준 벤치마킹 기획서 vs 학칙·위원회 심의 수반 심층 개편안)와 `INDEX.md`의 상태를 스스로 판단하여 작업 절차를 동적으로 수립하고, 실행 도중 새로운 쟁점 발견 시 계획을 스스로 수정한다.
- 사람은 절차를 일일이 지시하는 대신 로컬 지식 저장소(`INDEX.md`, `context/`)에 사실 오류, 시점 만료 문서, 정책 간 모순이 없도록 큐레이션하고 주요 분기점만 승인한다.

### 원칙 3. 3계층 점진적 컨텍스트 공개 (Progressive Disclosure)
컨텍스트 윈도우 포화와 주의력 분산(Context Rot)을 막기 위해 로컬 지식을 3계층으로 분리 로드한다.
1. **계층 1 — 상시 고정 맥락 (`context/`):** 작업 시작 시 기본 참조하는 얇은 헌법 문서 (`profile.md` 기관·학위과정 특성, `constraints.md` 행정·인프라 제약 조건, `glossary.md` 한·영 고등교육 거버넌스 및 학사 용어 대응표).
2. **계층 2 — 조건부 이슈 맥락 (`context/issues/` + `INDEX.md`):** `INDEX.md`의 한 줄 메타데이터와 상태값(`검토중` | `시행확정` | `폐기`, `기준일`)을 먼저 스캔하여 현재 주제와 직결된 유효 문서 1~2개만 선별 열람한다. **`폐기` 상태 문서는 참조 대상에서 자동 제외**한다.
3. **계층 3 — 대용량 아카이브 격리 발췌 (`archive/`):** 타 대학 발표자료, 대학협의회 연수 자료집, 장문 해외 보고서는 **메인 에이전트가 원문을 직접 열람하지 않는다.** 반드시 `source-extractor` 서브에이전트를 호출해 독립 컨텍스트에서 읽게 한 뒤 500토큰 이내 핵심 근거·수치·한계점·원문 인용구·시행 연도·URL만 반환받는다.

### 원칙 4. 컨텍스트 격리 기반 적대적 검증 (Clean-Slate Evaluator)
- 단일 세션 자가 검토 시 발생하는 맥락 고착 편향(Context Commitment Bias)을 제거하기 위해, 작성자와 완전히 분리된 백지상태 서브에이전트(`critic-evaluator`)를 둔다.
- `critic-evaluator`는 작성 과정의 대화 히스토리 없이 오직 **초안(`report.md`), 수집 원문 스냅샷(`sources/`), 평가 기준표(`governance/rubric.md`)**만 입력받아 교무위원·팀장 관점(예산·행정 부담·교원 수용성·학칙 충돌·폐지되거나 학부 전용인 해외 제도의 오인용·최근 2년 시점 유효성)에서 비판적으로 반박한다.

### 원칙 5. 내용·표현 계층 분리 (Markdown SSOT + 온디맨드 뷰 변환)
- 초안 집필 및 검증 단계에서는 공문서 개조식 기호 위계나 좁은 표 열 수 제약을 두지 않고 **무제약 표준 마크다운(`report.md`)**을 단일 원본으로 작성하여 추론 깊이와 다차원 비교 가독성을 극대화한다.
- 단, 표현 형식과 무관하게 **기획 논리 골격(① 현황 및 문제 정의 → ② 국내외 사례 비교 기준·근거 출처 → ③ KDI대학원 환경 및 제약 대조 → ④ 실행 방안 이원화: 교육혁신팀 단독 시행 가능 사항 vs 위원회 심의·학칙 개정 필요 사항)**은 코어 불변 조건으로 유지한다.
- 인터랙티브 단일 웹 문서(`html` 스킬)와 공식 결재·안건용 워드 변환(`docx` 스킬: 개조식 위계 `□ → ㅇ → - → ·` 및 세로 A4 기준 4~5열 이내 표 재구성)은 검증 완료 후 사용자가 명시적으로 호출할 때만 수행한다.

### 원칙 6. 거버넌스 회고 루프 (`retro` 스킬 — 무인 코어 자기개선 금지)
- 에이전트가 무인으로 코어 프롬프트를 덮어쓰는 자율 재귀 자기개선은 과적합과 프롬프트 부패를 유발하므로 엄격히 금지한다.
- 대신 실무자의 수정·반려 피드백이 발생했을 때 `/kdis-flow-harness:retro` 호출을 통해 다음 4단계를 수행한다:
  1. **교정 지점 진단:** 초안 대비 실무자가 직접 수정·지적한 차이를 분석해 일회성 선호인지 반복될 구조적 결함인지 판별.
  2. **새 지식 후보 및 4단계 강제 수단 배정:** 결함 성격에 따라 최적 층위를 매핑한다.
     - 사실·배경 누락 → `context/` 또는 `INDEX.md` 도메인 지식 편입
     - 유연한 판단 기준 → `governance/lessons.md` 연성 작성 수칙 추가 (최대 20개 상한선 유지)
     - 반복 누락되는 논리 요건 → `governance/rubric.md` 검토자 필수 반려 조건 추가
     - 100% 차단해야 할 객관적 규칙 → 로컬 워크스페이스 `.claude/settings.json` 결정론적 검증 훅·스크립트 제안
  3. **기존 장치 효과 평가:** 이미 `lessons.md`에 있는 수칙이 또 무시되어 사람이 교정했다면 텍스트 수칙 삭제 후 `rubric.md` 또는 결정론적 훅으로 **강제력 승격**을 제안하고, 과잉 제약이나 시점 만료 장치는 **완화·폐기**를 제안한다.
  4. **사람 최종 승인:** 변경 패키지를 출력하고 사용자가 승인(Y/N)한 항목만 로컬 워크스페이스 파일에 반영한다.

---

## 3. 디렉터리 구조 및 Claude Code 스펙 준수 규칙

### 필수 스펙 주의사항
1. **`.claude-plugin/` 폴더 내부에는 오직 `plugin.json`과 `marketplace.json`만 위치**해야 한다. `skills/`, `agents/`, `hooks/`를 `.claude-plugin/` 하위에 중첩 배치하면 로드에 실패하므로 반드시 플러그인 루트에 배치한다.
2. `plugin.json`의 `"name"` 필드는 소문자 케밥 케이스(`"kdis-flow-harness"`)만 사용한다 (공백·대문자 금지).
3. **Windows 한글 경로 및 UTF-8 안전성:** `hooks/` 내 모든 Python 스크립트는 최상단에 `sys.stdin.reconfigure(encoding='utf-8')` 및 `sys.stdout.reconfigure(encoding='utf-8')`, `sys.stderr.reconfigure(encoding='utf-8')`를 명시하여 Windows 기본 `CP949` 인코딩 충돌을 방지한다. `hooks.json`에서 스크립트 호출 시 경로 변수를 반드시 큰따옴표(`"${CLAUDE_PLUGIN_ROOT}/hooks/..."`)로 감싼다.

### [A] 플러그인 개발 저장소 (`kdis-flow-harness/` — GitHub 배포 대상)
```text
kdis-flow-harness/
├── ARCHITECTURE.md                  # 본 설계 기준 문서 (SSOT)
├── .gitignore                       # 임시 파일, __pycache__, 로컬 테스트 잔여물 제외
├── README.md                        # CLI 및 Desktop App 설치법, Enable auto-update 안내
├── .claude-plugin/
│   ├── plugin.json                  # 플러그인 메타데이터 (name: "kdis-flow-harness")
│   └── marketplace.json             # GitHub 기반 원클릭 마켓플레이스 등록 카탈로그
├── skills/
│   ├── init/SKILL.md                # 로컬 업무 폴더에 3계층 맥락·거버넌스 초기 구조 생성
│   ├── draft/SKILL.md               # 자율 절차 수립·동적 수정 기반 사례조사 및 기획보고서 집필
│   ├── ingest/SKILL.md              # 외부 연수·발표자료를 경량 마크다운+메타데이터 헤더로 전처리 및 INDEX 등록
│   ├── retro/SKILL.md               # 교정 지점 분석, 4단계 강제수단 배정, 기존 장치 효과 평가 및 승인 반영
│   ├── html/SKILL.md                # 검증된 report.md를 요약 카드·비교 탭·접이식 출처가 있는 단일 HTML로 렌더링
│   └── docx/SKILL.md                # 필요시에만 개조식 위계 및 세로 A4 표 규격 DOCX로 변환 (Python 스크립트 동반 가능)
├── agents/
│   ├── source-extractor.md          # 대용량 아카이브/웹 원문 격리 발췌 전용 서브에이전트 (Read/WebFetch 중심)
│   └── critic-evaluator.md          # 백지상태 적대적 검증 전용 서브에이전트 (읽기 전용 도구만 허용)
├── hooks/
│   ├── hooks.json                   # PreToolUse 이벤트 트리거 정의
│   └── check_query_leak.py          # 웹 검색 쿼리 내 미공개 내부 정책명·민감 패턴 유출 차단 스크립트
└── templates/                       # /kdis-flow-harness:init 실행 시 로컬 워크스페이스에 복사할 초기 양식
    ├── INDEX.template.md
    ├── profile.template.md
    ├── constraints.template.md
    ├── glossary.template.md
    ├── lessons.template.md
    ├── rubric.template.md
    └── sensitive_terms.template.json
```

### [B] 로컬 실무 워크스페이스 (`kdis-flow-workspace/` — `init` 스킬이 생성하는 구조)
```text
kdis-flow-workspace/
├── .claude/settings.json            # 회고 승인 후 추가된 로컬 프로젝트 전용 훅 설정
├── INDEX.md                         # 전체 내부 현안 및 외부 아카이브 색인 (상태값: 검토중/시행확정/폐기, 기준일 포함)
├── context/
│   ├── profile.md                   # KDI대학원 학위과정, 다국적 학생·영어 수업 특성 요약
│   ├── constraints.md               # 학칙·위원회 심의 경계, 교원 부담 최소화, IT/LMS 환경
│   ├── glossary.md                  # 한·영 학사 행정 및 고등교육 거버넌스 용어 매핑표
│   └── issues/                      # 현재 논의 중인 내부 정책 현안 마크다운 파일들
├── archive/                         # ingest 스킬로 경량화된 타 대학 사례·연수 자료집
├── governance/
│   ├── lessons.md                   # 승인된 연성 작성 수칙 (최대 20개 상한 관리)
│   ├── rubric.md                    # critic-evaluator가 사용하는 적대적 검증 체크리스트
│   └── sensitive_terms.json         # 웹 검색 쿼리에 절대 포함되면 안 되는 내부 고유 사업명·비공개 키워드 목록
└── reports/
    └── YYYYMMDD_주제슬러그/
        ├── plan.md                  # 모델이 자율 수립·수정한 조사 및 작성 계획
        ├── sources/                 # 제도명, 시행연도, 적용대상, 원문 URL, 원문 인용구(Quote) 스냅샷
        ├── evaluation.md            # critic-evaluator의 비판적 검증 리포트
        └── report.md                # 최종 마크다운 기획보고서 원본 (필요시 report.html, report.docx 파생)
```

---

## 4. 구성요소별 세부 구현 규격

### 4.1 매니페스트 규격 (`.claude-plugin/`)
- `plugin.json`: `name` (`"kdis-flow-harness"`), `version` (`"0.1.0"`), `description`, `author`, `repository`, `license` 포함.
- `marketplace.json`: 단일 GitHub 저장소를 Claude Code CLI (`/plugin install kdis-flow-harness --marketplace 계정명/kdis-flow-harness`) 및 Claude Desktop App (`Code 탭` -> `+` -> `Plugins` -> `Marketplaces`) 양쪽에서 인식할 수 있도록 표준 마켓플레이스 카탈로그 스키마(`name`, `owner`, `plugins` 배열 내 `"source": "./"`)를 준수한다.

### 4.2 Skills 프론트매터 및 작성 규격 (`skills/*/SKILL.md`)
- 모든 `SKILL.md`는 YAML 프론트매터(`name`, `description`, `argument-hint` 등)를 포함한다.
- `init`, `retro`, `html`, `docx`처럼 사용자가 명시적으로 실행해야 하는 관리·변환 스킬은 모델이 임의로 자동 호출하지 않도록 역할 경계를 명확히 기술한다.
- `draft` 스킬은 다음 안전장치와 자율성을 동시에 구현한다:
  - 작업 착수 시 `INDEX.md`와 `governance/lessons.md`를 먼저 확인하고 과업 복잡도에 맞춰 스스로 단계 계획을 세운다.
  - 경량 동향 확인은 원패스로 신속 처리하고, 본격 기획보고서는 **[승인 게이트 1: 조사 범위·비교 기준 확정]** 및 **[승인 게이트 2: 사례 비교 매트릭스 확인 및 제언 방향 조율]**에서 사용자의 짧은 피드백을 받은 뒤 본문 집필로 진입한다.
  - 해외 대학 사례 조사 시 최근 2년 이내 개정 여부를 우선 확인하고, 학부 전용 제도와 대학원(석·박사·전문·특수대학원) 적용 제도를 엄격히 구분해 `sources/`에 원문 인용구와 함께 기록한다.
  - 국문 기획보고서 확정 후 필요시 `context/glossary.md`를 참조해 외국인 교원·학생 안내용 영문 요약문 파생을 지원한다.

### 4.3 Sub-agents 규격 (`agents/*.md`)
- YAML 프론트매터에 `name`, `description`, `tools`를 명시한다.
- `source-extractor`: `Read`, `Grep`, `Glob`, `WebFetch`, `WebSearch` 도구를 사용하여 원문을 읽고 정형화된 발췌 요약(제도명, 시행·개정 연도, 적용 대상, 핵심 메커니즘, 한계점, 원문 Quote, URL)만 반환한다.
- `critic-evaluator`: 파일 임의 수정을 막기 위해 **`Read`, `Grep`, `Glob` 읽기 전용 도구만 허용**한다. `governance/rubric.md`와 `sources/` 스냅샷을 대조하여 출처 환각·연도 누락·학부 사례 오인용·기관 제약 미반영 항목을 `Pass / Needs Revision`과 구체적 수정 지시로 반환한다.

### 4.4 결정론적 보안 훅 규격 (`hooks/`)
- `hooks/hooks.json`: `PreToolUse` 이벤트에서 `WebSearch|WebFetch` 매처를 감시하여 `python "${CLAUDE_PLUGIN_ROOT}/hooks/check_query_leak.py"`를 실행한다.
- `hooks/check_query_leak.py`:
  - 표준 입력(`stdin`)으로 전달된 JSON 페이로드에서 검색 쿼리 및 URL 파라미터를 추출한다.
  - 로컬 워크스페이스의 `governance/sensitive_terms.json`(존재할 경우)에 정의된 미공개 내부 안건명·고유 사업명·대외비 수치 패턴이 포함되어 있는지 검사한다 (단순 `'KDI'`나 `'KDIS'` 같은 공개 기관명 자체는 오탐 방지를 위해 기본 차단하지 않음).
  - 민감어 감지 시 **`stderr`로 차단 사유와 일반화된 학술·정책 키워드로 재검색하라는 안내를 출력하고 종료 코드 `2`(`sys.exit(2)`)를 반환**하여 Claude Code가 도구 실행을 즉시 중단하고 쿼리를 안전하게 재작성하도록 강제한다. 이상이 없으면 `sys.exit(0)`을 반환한다.

---

## 5. 단계별 구현 로드맵 (Implementation Phases)

에이전트는 한 번에 모든 파일을 무리하게 생성하지 말고, 아래 단계별로 구현 및 정적 검증을 거치며 완성도를 높인다.

- **[Phase 1] 기반 스캐폴딩 및 워크스페이스 초기화**
  - `.gitignore`, `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` 작성
  - `templates/` 하위 7개 초기 마크다운·JSON 템플릿 작성 (KDI대학원 기본 맥락 초안 반영)
  - `skills/init/SKILL.md` 작성 (멱등성 보장: 이미 존재하는 로컬 파일을 덮어쓰지 않고 누락된 폴더·파일만 안전하게 생성)
- **[Phase 2] 최소 기능 코어 3종 구현**
  - `agents/source-extractor.md` 및 `agents/critic-evaluator.md` 작성
  - `hooks/hooks.json` 및 Windows UTF-8 안전 처리가 적용된 `hooks/check_query_leak.py` 작성
  - 자율 절차 수립·동적 수정 로직이 담긴 `skills/draft/SKILL.md` 작성
- **[Phase 3] 지식 아카이빙 및 거버넌스 회고 확장**
  - 외부 자료 경량 변환 및 색인 자동 갱신을 수행하는 `skills/ingest/SKILL.md` 작성
  - 교정 지점 분석 → 4단계 강제 수단 배정 → 기존 장치 승격·폐기 평가 → 사용자 승인을 수행하는 `skills/retro/SKILL.md` 작성
- **[Phase 4] 온디맨드 출력 뷰 및 GitHub 배포 마무리**
  - 반응형 단일 파일 대시보드·탭·출처 토글을 생성하는 `skills/html/SKILL.md` 작성
  - 공공기관 개조식 위계 및 세로 A4 표 규격 워드 문서를 생성하는 `skills/docx/SKILL.md` (및 보조 변환 스크립트) 작성
  - CLI 및 Claude Desktop App 설치 절차와 외부 GitHub 마켓플레이스 `Enable auto-update` 활성화 안내가 포함된 `README.md` 작성
