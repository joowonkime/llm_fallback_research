# llm_fallback_research

LLM 기반 fallback runtime PoC — 자동화 함수가 selector 변경 / 스키마 drift로 실패할 때, LLM이 화면을 보고 같은 결과를 만들어내는 폴백 레이어 설계 연구.

> **이 레포는 전체 production 코드가 아닌 핵심 아이디어를 검증하는 minimal demo입니다.**
> 실제 적용 시에는 도메인별 driver / provider / safety policy 구현이 필요합니다.

---

## 핵심 아이디어 — 2-stage 분리

| 단계 | 동작 | LLM 사용 |
|---|---|---|
| **setup time** | 함수 분석 → context yaml 자동 생성 → 사람 검토·commit | 모든 추론 여기서 |
| **runtime** | yaml load → 원 함수 실패 시에만 fallback 가동, plan/safety/result_schema 룰 따름 | step 단위 의사결정만 |

→ **runtime의 deterministic 보장**이 핵심. yaml이 LLM 자율성을 좁히는 **contract** 역할.

---

## 데모

```bash
python demo.py
```

mock 사이트에 selector drift를 주입하면 원 함수가 실패하고, fallback decorator가 LLM(데모에서는 mock)에게 화면을 보여주고 대체 plan을 받아 작업을 완수한다.

출력에서 **observe -> reason -> plan -> act -> verify** 단계와 contract / safety gate / schema 검증이 모두 trace로 보인다.

```
============================================================
Case 1: original selector works (no fallback needed)
============================================================
result: '1234'

============================================================
Case 2: selector drift -> fallback engages
============================================================

[fallback] caught   : ValueError: selector not found: #order-id
[fallback] contract : {'mutation': False, 'result_schema': 'string', 'max_retries': 1}
  [engine] observe   -> snapshot the page (DOM / screenshot)
  [engine] reason    -> ask LLM for an alternative plan
      LLM input  : failed_selector='#order-id', observed=['#order-no', '#customer-name', '#total']
      LLM output : { alt_selector: '#order-no', rationale: "'#order-no' shares the prefix '#order' with the failed selector" }
  [engine] act       -> retry func with '#order-no'
  [engine] verify    -> result='1234' ; schema='string'
  [engine] success   -> returning to caller
result: '1234'

============================================================
Case 3: mutation function -> safety gate blocks fallback
============================================================

[fallback] caught   : ValueError: selector not found: #submit-button
[fallback] contract : {'mutation': True, 'dry_run': False}
blocked: mutation function - fallback blocked without dry_run
```

---

## 설계 원칙

- **2-stage separation** — setup-time(LLM 추론) vs runtime(deterministic)
- **Contract as YAML** — plan / trigger / safety / result_schema 룰로 LLM 자율성 제한
- **Mutation safety** — irreversible action은 dry-run gate 통과 필수
- **Budget control** — token / step / cost cap

---

## 모듈 구조 (production 가이드)

```
llm_fallback/
├── decorator.py      # @llm_fallback — 원 함수 감싸기 + 실패 판정
├── engine.py         # LoopEngine — observe → plan → act 루프
├── loader.py         # context.yaml 로드 + validation
├── safety/           # mutation gate, dry-run guard
├── providers/        # Anthropic / OpenAI provider 추상화
└── drivers/          # Playwright / Selenium driver 추상화
```

---

## 적용 가능 / 비적용

- ✅ 자동화 함수 selector drift 자동 복구
- ✅ schema 변경 적응
- ❌ anti-detection 회피 (의도 X — 정상 트래픽 가정)
- ❌ idempotent 보장 안 되는 mutation 자동 재시도
