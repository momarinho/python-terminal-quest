# Auditoria Pedagógica v2 — Python Terminal Quest (`docs/PEDAGOGICAL_AUDIT_V2.md`)

> **Escopo / Scope:** Síntese técnica dos **Track Benchmark Audits (Phase 1)** nos Módulos 00–10 (Tracks 0–3) e das **Blind Student Simulations (Phase 2)** nos estágios `01-06`, `03-06`, `04-05`, `06-06`, `08-03` e `10-04`.
> **Objetivo:** Transformar os achados em um plano de correção acionável antes/durante o overhaul de UX do `AssessmentWorkspace`, preservando a arquitetura offline determinística do currículo.

---

## 1. Veredito Executivo & Posicionamento Comparativo (Executive Verdict & Comparative Positioning)

### Veredito Geral / Overall Verdict

O currículo v2 de **Python Terminal Quest** atinge um nível **genuinamente próximo de produção (production-first)** nos estágios de código e depuração. A escolha de portas via `Protocol` + injeção determinística de relógios, resolvers DNS, transports HTTP (`httpx.MockTransport`), listeners SQLAlchemy (`before_cursor_execute` / `after_commit`), barreiras `threading.Event` e cancelamento ASGI permite testar **invariantes reais de engenharia** sem rede externa, flakes ou mocks frágeis.

Nas **6 simulações de estudante às cegas (Blind Student Simulations)** (`01-06`, `03-06`, `04-05`, `06-06`, `08-03`, `10-04`), **100% (6/6) obtiveram `canSolveWithoutGuessing: true`** — ou seja, um engenheiro competente consegue implementar e passar nesses estágios a partir de `concept.md` e `starter/` sem adivinhar contratos ocultos. **Contudo**, os **Track Audits completos** revelaram:

1. **Contratos quebrados e contradições inter-módulos (P0)** em estágios não amostrados na simulação (notadamente a reversão de Confused Deputy `09 -> 10-07`, vulnerabilidades vivas na solução/especificação de AppSec `06-05`/`06-06`/`06-07`, contratos ausentes em `00-05`/`01-02`/`01-07`/`04-07`/`05-06` e traps de concorrência em `02-04`/`02-07`/`05-03`/`05-07`).
2. **Lacunas de profundidade vs. referências de mercado (P1)**, regressões em estágios `BOSS` (`05-07`, `07-07`, `09-07`, `10-07`) e excesso de spoilers em `concept.md` e `hints.yaml`, reduzindo o esforço de *active recall*.
3. **Distratores artificiais ("strawmen") e vazamento de resposta em estágios não-codificados (P2)** (`BRIEFING`, `PR_REVIEW`, `TRADE_OFF_QUIZ`), que hoje enfraquecem a avaliação conceitual e representam a maior alavanca para o próximo overhaul do `AssessmentWorkspace`.

### Posicionamento Comparativo vs. Benchmarks da Indústria

| Benchmark / Referência | Onde o Currículo Já Brilha (Strengths) | Principais Lacunas (Key Gaps) |
| :--- | :--- | :--- |
| **Fluent Python / Effective Python / Python 3.13 & pytest 8** (M0–M2) | `Decimal` vs. IEEE-754/`bool`-is-`int` (`00-02`), `os.replace` + `fsync` (`00-05`), mutable defaults & keyword-only args (`00-02`/`00-06`), `from exc`, frozen/slotted dataclasses (`00-04`/`00-07`), `SecretStr` + `TypeAdapter` (`01-03`), `tracemalloc.is_tracing()` (`02-02`), `MockTransport` + `sleep_fn` (`02-04`/`02-07`). | Ausência prática de custom context managers (`__enter__`/`__exit__`, `@contextmanager` prometidos em `00-05`), decorators, closures/LEGB, dunder data model e `itertools`; `01-04` não exige escrever `@pytest.fixture`/`parametrize`/`conftest.py`; `ExceptionGroup`/`except*` (PEP 654), `asyncio.to_thread`, `asyncio.Queue` e `pytest-asyncio` não são exercitados em código. |
| **Cosmic Python** (M0–M1) | Inversão de dependência com `Protocol`, camadas unidirecionais (`01-01`/`01-02`), Fake/Stub/Spy doubles (`01-04`), refatoração guiada por characterization tests (`01-06`). | Para em stateless Service + Repository + Gateway: não introduz **Entities vs. Value Objects**, **Unit of Work (UoW)** explícito nem **Domain Events / Message Bus**. |
| **Use The Index, Luke / DDIA / SQLAlchemy 2.0 + FastAPI** (M3–M4) | `EXPLAIN QUERY PLAN` e query counters reais (`03-02`/`03-03`), otimismo com `version_id_col` (`03-05`/`03-07`), Expand-and-Contract em `PERF_BUDGET` (`03-06`), SSE cancellation (`04-05`), `ContextVar` + RFC 9457 (`04-07`). | Faltam SARGability, partial/expression/`INCLUDE` indexes, `EXPLAIN (ANALYZE, BUFFERS)`, `FOR UPDATE SKIP LOCKED` em código, Write Skew/SSI, `AsyncSession`/`lazy='raise'`, DDL `CONCURRENTLY`/`NOT VALID`; SSE usa `asyncio.Queue` ilimitada e não aborda `Depends(get_db)` pool exhaustion nem `Last-Event-ID` replay. |
| **AWS Builders' Library** (M5) | Idempotency keys + Transactional Outbox (`05-02`), Circuit Breaker thread-safe liberando lock antes de I/O (`05-03`), webhooks HMAC + anti-replay (`05-04`), `incident.log` em `BUG_HUNT` (`05-06`). | Jitter exigido em `05-01` falta em `05-04`/`05-02`/`05-07`; faltam connect/read timeouts, deadline propagation, retry budgets, load shedding (`429`/`503`), backpressure limitado e dedup persistido na mesma transação ACID (`05-04` usa memória). |
| **OWASP API Top 10 (2023) & AppSec** (M6) | Cobertura sólida de **API1 (BOLA)**, **API3 (BOPLA)** e **API7 (SSRF)** com verificação determinística de IPv4-mapped IPv6 e timing parity (`06-04`/`06-06`/`06-07`). | Ausentes **API5 (BFLA)**, **API6 (Business Flows)**, **API9 (Inventory)** e **SSTI**; parciais **API2** (JWT `alg`/`exp`/`aud`/`iss`) e **API4** (rate limiting HTTP / timeouts SSRF); falhas vivas na referência (`06-05` YAML alias bomb, `06-06` BOLA no endpoint `/artifacts`, `06-06`/`06-07` vazamento de `str(exc)` e ausência de pinned-IP contra DNS rebinding). |
| **Anthropic / DeepLearning.AI / HF Agents / MCP Spec / OWASP LLM & Agentic** (M7–M10) | Arquitetura FDE anti-overengineering (quando **não** usar framework/VDB/Dual-LLM/multi-agent), `Decimal` micro-cent USD, TTFT vs. TPOT, PII pre-flight, isolamento pré-retrieval contra vazamento BM25 IDF (`08-03`), path confinement com symlinks, `BudgetLedger` atômico e retomada HITL idempotente (`10-04`). | Evals de `M10` cobrem apenas overlap lexical em 1 tentativa (sem `pass@k`/`pass^k`, LLM-as-a-judge calibrado ou trajetória); faltam fan-out paralelo e Evaluator-Optimizer; RAG (`M08`) sem situating summaries nem cross-encoder em código; MCP (`M09`) sem `prompts/*`, OAuth 2.1, `isError: True` nem defesa contra tool-metadata poisoning / rug-pull; contradição de `tenant_id` entre `M09` e `10-07`. |

---

## 2. Achados P0 — Contratos Ocultos, Contradições & Bugs Críticos (P0 Findings)

> **Resumo da Triagem:** Nenhum dos 6 estágios testados nas Blind Student Simulations (`01-06`, `03-06`, `04-05`, `06-06`, `08-03`, `10-04`) bloqueou resolução (`canSolveWithoutGuessing: true`), mas todos revelaram bordas/ambiguidades menores, enquanto o Track Audit encontrou **7 grupos de P0 reais** em estágios críticos que comprometem correção técnica, segurança ou continuidade entre módulos.

### `P0-1` — Contradição Direta de Confused Deputy entre M09 e `10-07`
- **Escopo:** `09-01`, `09-03`, `09-05` (q2), `09-07` vs. `10-07` (`starter/mcp_tools.py`, `tests/test_governed_triage.py`).
- **Problema:** Todo o Módulo 09 proíbe estritamente expor `tenant_id` nos schemas Pydantic de argumentos de ferramentas e exige levantar `ToolPolicyError` / `POLICY_DENIED (-32001)` imediatamente se `'tenant_id'` aparecer em `raw_args`. Em contraposição direta, `10-07` **exige** `tenant_id` em `LookupTicketArgs` e `EscalateIncidentArgs` e testa `args.tenant_id == caller_tenant_id`.
- **Impacto:** O aluno que internaliza a regra central de segurança de M09 é forçado a violá-la no BOSS final do curso (`10-07`), quebrando coerência arquitetural.

### `P0-2` — Falhas Vivas de Segurança & Especificação em AppSec (`06-05`, `06-06`, `06-07`)
- **Escopo:** `06-05`, `06-06` (`solution/app.py`, `concept.md`), `06-07` (`concept.md`, `solution/auth.py`, `hints.yaml`).
- **Problemas:**
  1. `06-06/solution/app.py`: `GET /artifacts/{file_path:path}` permanece sem escopo por `tenant_id` — uma **vulnerabilidade BOLA viva** dentro da solução de referência.
  2. `06-05`: Executa `yaml.safe_load` *antes* de `_nesting_depth`, permitindo expansão em memória de YAML alias bombs.
  3. `06-06` & `06-07`: Retornam `str(exc)` cru em respostas HTTP 400 (OWASP API8 error exposure) e passam URLs em string em vez de IPs fixados (pinned IPs) ao fetcher (risco de DNS-rebinding / TOCTOU).
  4. `06-07`: `concept.md:7` especifica "exactly one dot" em `X-API-Key`, mas `solution/auth.py` aceita múltiplos pontos via `split('.', 1)`; `hints.yaml:8` cita uma exceção inexistente (`BlockedTargetError`).
  5. *(Blind Student `06-06`)* `concept.md` usa a notação abreviada `addr.ipv4_mapped or addr`, que dispara `AttributeError` em `ipaddress.IPv4Address` se o aluno não adicionar o guard `isinstance(addr, ipaddress.IPv6Address)` (só explicado no Hint 3), e não define comportamento para `resolver(hostname)` retornando `[]`/IP inválido nem case-insensitivity de `Location`.

### `P0-3` — Contradição `starter/` vs. `tests/` e Símbolos Subespecificados em `01-06`
- **Escopo:** `01-06` (`starter/legacy_billing.py`, `tests/test_legacy_billing.py`, `concept.md`, `lesson.yaml`).
- **Problemas:**
  1. `tests/test_legacy_billing.py` afirma `not hasattr(legacy_billing, "_LEDGER")`, porém `starter/legacy_billing.py` define `dump_legacy_ledger()` referenciando `_LEDGER`, e `concept.md` não instrui explicitamente a remoção de `_LEDGER` e `dump_legacy_ledger()` (dizendo apenas "never mutates module-level `_LEDGER`").
  2. *(Blind Student `01-06`)* `default_utc_clock` aparece em `concept.md` (`clock or default_utc_clock`) sem seção indicando se é export público obrigatório; `InMemoryInvoiceRepository.list_by_customer` não define `.strip()` vs. comparação exata; `InvoiceRepository(Protocol)` não indica se `@runtime_checkable` é esperado.

### `P0-4` — Contratos Prometidos Ausentes e Lacunas em Testes de Track 0–1 (`00-02`, `00-05`, `00-07`, `01-02`, `01-07`, `02-02`)
- **Escopo & Problemas:**
  - `00-05`: `lesson.yaml` promete `"context-managed timing scopes"`, ausentes de `concept.md`, `starter/io_tools.py` e `tests/test_io_tools.py`. Além disso, `test_io_tools.py` nunca testa limpeza de arquivo `.tmp` órfão em falha de `atomic_write_text`.
  - `01-02`: `lesson.yaml` e `concept.md` ensinam `"Modular src/ Layout, pyproject.toml & Breaking Circular Imports"`, mas `starter/` tem arquivos planos (`domain.py`, `ports.py`, `service.py`) sem `src/` ou `pyproject.toml`, e `tests/test_architecture.py` não valida que `from domain import ShipmentOrder` foi movido para `if TYPE_CHECKING:` (o starter passa sem alteração).
  - `01-07`: `tests/test_billing_core.py` tem teste nomeado `..._processes_subscription_and_usage` que **nunca testa** um comando `'usage'` válido, não testa limites de `tax_rate` nem verifica isolamento `TYPE_CHECKING` em `ports.py`.
  - `00-02` & `00-07`: `00-02/tests/test_pricing.py` não testa `amount_str` negativo/zero nem `override_rate` inválido (`< 0` ou `>= 1`) especificados em `concept.md`; `00-07/tests/test_pipeline.py` nunca importa ou valida `LedgerEntry` (que também não possui guard em `__post_init__`).
  - `02-02`: `starter/runtime_pools.py` já traz `ThreadSafeCounter.value` sem `self._lock` (sem teste de concorrência em leitura), e `tests/test_runtime_pools.py` não verifica `tracemalloc.stop()` quando `is_tracing()` começou `False`.

### `P0-5` — Contratos Ocultos e Armadilhas de Hang em Track 2 (`03-06`, `04-07`, `05-06`)
- **Escopo & Problemas:**
  - `03-06`: `concept.md:14` e `hints.yaml` mandam `insert_v2_account` fazer dual-write em `plan_tier` + `tier_code` "durante a janela de coexistência", mas `tests/test_migration_ops.py:97` chama `insert_v2_account` **após** `contract_schema` dropar `plan_tier` — falhando com `OperationalError` se o aluno não inspecionar colunas existentes na escrita. *(Blind Student `03-06` também apontou ausência de fórmula explícita de commits == batches vs. trailing empty `SELECT`.)*
  - `04-07`: `concept.md:31` omite o schema exato do payload JSON de SSE, enquanto `tests/test_gateway.py:120-121` faz assertions literais por substring formatada (`'"policy_id": "p-sse"'`, `'"request_id": "trace-sse"'`).
  - `05-06`: Nem `concept.md` nem `hints.yaml` alertam contra chamar `done_event.wait()` sem timeout antes de checar `_shutdown_event`, fazendo `test_drain_timeout_requeues_slow_job_safely_and_closes_once` travar por `0.40s` e falhar.

### `P0-6` — Anti-Padrões de Concorrência & Lacunas de Protocolo em Soluções de Referência (`02-04`, `02-07`, `05-03`, `05-07`, `09-02`)
- **Escopo & Problemas:**
  - `02-04/solution/async_fetcher.py` e `02-07/solution/client.py` mantêm `async with self._sem:` **ao redor de** `await self.sleep_fn(...)` no exponential backoff — esgotando slots saudáveis durante sleeps de retry em vez de adquirir o semáforo por tentativa.
  - `05-03` e `05-07`: `CircuitBreaker.call` captura `BaseException` em vez de `Exception`.
  - `09-02`: `concept.md` referencia a especificação MCP `2026-07-28` enquanto fixa `PROTOCOL_VERSION='2024-11-05'` sem nota explicativa; `MCPServer.register_tool` aceita `input_schema` mas nunca valida contra ele (`test_mcp_runtime.py` depende de o handler lançar `ValueError` em `int('not-an-int')` para retornar `-32602`).

### `P0-7` — Drift de Contratos/Terminologia em Track 3 & Bordas Não-Bloqueantes das Simulações (`04-05`, `08-03`, `08-04..10-07`, `10-04`)
- **Drift Track 3:**
  - Motivos de falha de groundedness mudam sem aviso: `08-04` (`'unsupported_claims'`) -> `08-06` (`'unsupported_claim'` singular + `'uncited_sentence'`) -> `08-07` (`'uncited_sentence'` + `'unsupported_claims'` + `'offline_fallback'`/`'offline_extractive'`).
  - Tokenização muda entre módulos: `08-04` (`[a-z0-9_]+`, `len >= 4` ou dígito) -> `10-05` (`[a-z0-9]{3,}`, descarta números de 1–2 dígitos) -> `10-07` (`[a-z0-9]{2,}`).
- **Ambiguidades menores das Blind Student Simulations (não-bloqueantes, mas recomendadas para polimento):**
  - `04-05`: Esclarecer se `EventItem.data` multi-linha deve ser dividido em múltiplas linhas `data:`, se `self._seq` incrementa quando `event_id` explícito é passado, como tratar `max_events <= 0`, e alinhar `'X-Accel-Buffering': 'no'` entre `concept.md` e `hints.yaml` (Hint 3).
  - `08-03`: Esclarecer rank 1-based no RRF (`1 / (rrf_k + rank)`), desempate e participação de chunks com score `0` nas listas BM25/vector antes do RRF, soma vs. deduplicação de termos repetidos na query BM25, e atomicidade de `add_chunks` em caso de `ValueError`.
  - `10-04`: Esclarecer formato de `checkpoints.updated_at`, bounds check `0 <= snapshot.next_step_index < len(steps)` para lançar `InvalidResumeStateError` (em vez de `IndexError`), e comportamento ao chamar `start()` duas vezes com o mesmo `run_id`.

---

## 3. Achados P1 — Lacunas Pedagógicas & Saltos de Progressão (P1 Gaps & Progression Jumps)

### `P1-1` — Lacunas de Python Idiomático, Pytest Real & Cosmic Python (M0–M1)
- **M0:** Faltam custom context managers (`__enter__`/`__exit__`, `@contextmanager`), decorators, closures/LEGB, dunder methods (`__len__`, `__getitem__`, `__repr__`) e `itertools` (`islice`/`batched`).
- **M1:** Faltam **Entities vs. Value Objects**, **Unit of Work (UoW)** explícito e **Domain Events / Message Bus**. Em `01-04` (`doubles.py`), o aluno escreve apenas uma função `verify_reset_service_contract` — nunca escreve testes pytest reais, `@pytest.fixture`, `@pytest.mark.parametrize`, fixtures com `yield` teardown ou `conftest.py`. Faltam checks de `mypy` e direção de imports em `01-02`/`01-07`.

### `P1-2` — Lacunas de `asyncio` Moderno (Python 3.13) & `pytest-asyncio` (M2)
- `ExceptionGroup` / `except*` (PEP 654) é explicado em `02-03/concept.md`, mas nunca testado em `02-03/tests/test_async_orchestrator.py` nem praticado em M2.
- `asyncio.to_thread` e `asyncio.Queue` backpressure ficam restritos a briefings (`02-01`, `02-05`).
- Todos os testes de M2 usam `asyncio.run()` dentro de testes síncronos, omitindo `pytest-asyncio` (`asyncio_mode='strict'`, escopo de fixtures async). `02-06` volta a usar `asyncio.wait_for` no lugar de `asyncio.timeout` (`02-03`/`02-07`) sem justificar o trade-off, e `02-01` não menciona o build experimental free-threaded (`--disable-gil`) do Python 3.13.

### `P1-3` — Lacunas de PostgreSQL Interno & SQLAlchemy 2.0 Assíncrono (M3)
- `03-01`/`03-02` omitem SARGability, índices parciais/de expressão/covering (`INCLUDE`), mecânica de buffers/sort-spill no `EXPLAIN (ANALYZE, BUFFERS)` e trade-off entre row-value keyset `(created_at, id) < (:ts, :id)` (single range scan) vs. expansão com `OR` (e `03-02/tests` aceita índices incompletos que geram `USE TEMP B-TREE FOR ORDER BY`).
- `FOR UPDATE SKIP LOCKED` é apenas conceitual (`03-01`/`03-04`); `03-05` omite lock ordering e Snapshot Isolation / Write Skew / SSI.
- `03-03/concept.md` omite a assinatura de 6 argumentos de `before_cursor_execute`. Ausentes de todo M3: `AsyncSession` (`expire_on_commit=False`, `MissingGreenlet`), `lazy='raise'`, PgBouncer/pooling e DDL `CONCURRENTLY` / `NOT VALID`.

### `P1-4` — Lacunas de FastAPI de Produção & SSE (M4)
- Não são exercitados anti-patterns críticos de SSE: injetar `Depends(get_db)` em endpoint SSE de longa duração (exaustão de pool), bloquear o event loop dentro do generator, backpressure com fila limitada (`04-05`/`04-07` usam `asyncio.Queue` ilimitada + `put_nowait`) e replay via `Last-Event-ID` (mesmo emitindo frames `id:`).
- `04-02` usa repositório global de módulo em vez de ciclo `yield Depends(get_db)` com commit/rollback (e `starter/errors.py` importa FastAPI, vazando FastAPI transitivamente em `service.py`); handlers RFC 9457 de `04-02`/`04-07` ignoram `StarletteHTTPException` (404/405) e 500 não tratados; `04-04` cita cache stampede sem implementá-lo e não faz eviction de deques ociosas no rate limiter.

### `P1-5` — Lacunas de Resiliência Distribuída (M5)
- Jitter é exigido em `05-01`, mas ausente em `05-04` (`compute_backoff_seconds` determinístico) e em `05-02`/`05-07` (`outbox_events` sem `next_retry_at`/backoff).
- Faltam nos estágios de código: timeouts de connect/read, deadline propagation, retry budgets, classificação retryable vs. poison payload, load shedding (`429`/`503`), backpressure limitado e comparação CDC/WAL tailing vs. polling do Outbox (DDIA).
- `05-04` armazena `processed_ids` em memória em vez de persistir chaves de deduplicação na mesma transação ACID do banco (e duplica `DeadLetterRecord` em reentrega).

### `P1-6` — Cobertura Parcial de OWASP API Top 10 & Over-Scaffolding (M6)
- Ausentes: **API5 (BFLA role vs. object checks)**, **API6 (Sensitive Business Flows)**, **API9 (Improper Inventory)** e **Python SSTI**.
- Parciais: **API2** (falta validação JWT `alg`/`exp`/`aud`/`iss` e rate limit em auth), **API4** (falta rate limit HTTP e timeouts/limites de tamanho em SSRF).
- `06-03/starter/app.py` já vem quase resolvido (extração de ator e projeção DTO prontas, ~4 linhas para editar) e confia diretamente em `X-Tenant-ID`/`X-User-ID` sem documentar premissas de gateway confiável; `06-07` não testa negativamente timing parity (dummy-hash), credenciais via `http://`, extensões/`max_bytes` no vault nem rejeição `422` de campos extras.

### `P1-7` — Lacunas de Evals, Padrões Agênticos, RAG Avançado & Segurança MCP/LLM (M7–M10)
- **Evals (`M10`):** Avaliação estocástica multi-trial (`pass@k` vs. `pass^k` em 3–5 execuções), LLM-as-a-judge calibrado com rubrica, métricas de trajetória (ordem/precisão de tool calls) e separação capability vs. regression evals existem apenas em prosa (`10-01`, `10-05`); `10-05`/`10-07` implementam só overlap lexical determinístico em 1 execução e checagem de 1 `chosen_tool`.
- **Padrões Agênticos (`M07`/`M09`/`M10`):** Faltam fan-out/scatter-gather paralelo, loop Evaluator-Optimizer, trade-off `CodeAgent` vs. JSON tool-calling e structured outputs nativos com constrained decoding (prosa em `07-03`/`09-03`).
- **Agentic RAG (`M08`):** `08-02` usa `context_prefix` manual estático (sem situating summary ou small-to-big parent expansion); cross-encoder reranking e Multi-Query RRF ficam apenas em quiz/prosa (`08-05`/`08-07`); grounding lexical (`08-04`/`08-07`) não detecta inversão de negação (`"not rotated"`) e rejeita paráfrases válidas.
- **MCP & OWASP Agentic (`M09`):** Primitiva `prompts` (`prompts/list`, `prompts/get`) ensinada em `09-01` é explicitamente não implementada (`09-02` testa `METHOD_NOT_FOUND -32601`); falta OAuth 2.1 / validação de token com audience binding para Streamable HTTP (`CallerContext` é confiado diretamente em `09-03`/`09-07`); `isError: True` de aplicação em `tools/call` não é exercitado (`09-02` fixa `isError: False`); **tool-metadata poisoning / rug-pull** em `tools/list`, output handling (SQLi/XSS além de flags `tar`) e defesa contra KB/RAG poisoning (**ASI06**) faltam ou são só texto.

### `P1-8` — Whiplash de Progressão & Regressões nos Estágios BOSS
- `03-05 -> 03-06`: `03-05` faz `nullable=False` + `UPDATE` ilimitado + índice não-concorrente em 1 migração imediatamente antes de `03-06` ensinar que isso derruba produção.
- `03-07`: Faz over-scaffolding de `version_id_col` e `list_orders_dto`, mas não tem query counter em `reserve_order`/`cancel_order`.
- `04-02 -> 04-03 -> 04-07`: `04-02` introduz RFC 9457, `04-03` regride para `HTTPException` cru sem explicar o recuo pedagógico, e `04-07` reunifica ambos.
- `05-07` (BOSS): Copia `05-03/starter/breaker.py` quase literalmente enquanto abandona o HMAC + backoff de `05-04` e simplifica o drain por sinal/timeout de `05-06` para uma flag entre linhas.
- `07-07` omite o cache TTL isolado por tenant de `07-06`; `09-07` abandona o guard de flag/argument-injection CLI de `09-06`; `10-07` troca `compute_groundedness` e `max_cost_regression_ratio` (`10-05`) por um `grounded: bool` pré-computado.

### `P1-9` — `concept.md` & `hints.yaml` com Spoilers Excessivos Enfraquecendo Active Recall
- **M0–M2:** Em todos os 15 estágios de código, Hints 2 e 3 entregam código quase literal (`00-03` dict comprehension, `01-03` `Annotated`/`TypeAdapter`, `02-02` branch `tracemalloc.is_tracing()`, `02-04` `base_delay * (2 ** attempt)`).
- **M4–M6:** `hints.yaml` frequentemente parafraseia `concept.md` ou entrega símbolos exatos (`04-06`, `06-06`). *Nota positiva:* as Blind Student Simulations confirmaram que `01-06`, `03-06`, `08-03` e `10-04` possuem escalada progressiva exemplar sem entregar código pronto (precisando apenas remover a linha literal de Python no Hint 3 de `06-06` e ajustar Hint 3 de `04-05`).
- **M7–M10:** `concept.md` de `07-02..10-07` lê como pseudocódigo linha a linha (regexes exatos, fórmulas, fluxos), e os estágios de descoberta (`08-06` `WRITE_THE_TEST`, `09-06` & `10-06` `BUG_HUNT`, além de `06-06/pr_notes.md`) revelam todos os nomes de funções, causas-raiz e correções antes de o aluno investigar o incidente ou a suíte.

---

## 4. Achados P2 — Oportunidades nos Estágios Não-Codificados & Pareamento com o Overhaul do `AssessmentWorkspace` (P2 Teaching & UX/UI Opportunities)

Os estágios não-codificados (`BRIEFING`, `PR_REVIEW`, `TRADE_OFF_QUIZ`) têm excelente realismo de cenário e boas explicações no campo `why`, mas sofrem de **vícios estruturais de elaboração de questões** que permitem acertar por eliminação visual/léxica sem raciocínio arquitetural.

### `P2-1` — Distratores "Strawman" e Premissas Tecnicamente Impossíveis (M0–M10)
Quase todo quiz apresenta opções erradas triviais em vez de erros plausíveis de engenheiros plenos/seniors:
- **Track 0–1:** `Decimal bypasses the GIL` / `json.dumps natively serializes Decimal` (`00-01`); `tuple[float, list[str]] triggers SyntaxError in Python 3.13` (`00-06`); `Fakes automatically skip running pytest assertions in CI` (`01-01`); `Decimal 25.00 degrades SQLite compatibility` (`01-05`); `Python raises RuntimeError whenever sync functions are called from async def` (`02-01`); `uvicorn --timeout-keep-alive 120s` / `max_workers=32 in 512MB RAM` (`02-05`).
- **Track 2:** `table lock for every SELECT` (`03-01`); `PostgreSQL cannot allow two workers to read the same table concurrently` / `drop ORDER BY` (`03-04`); `ContextVarAlreadySetError` / `Buffer the entire stream in a Python list before returning JSONResponse` (`04-01`); `Celery does not support exponential backoff` / `FastAPI services cannot verify HMAC signatures across separate containers` (`05-01`, `05-05`); `check tenant_id only on GET` / `system prompt eliminates SSRF/traversal` (`06-01`).
- **Track 3:** `estimate cost in float only after provider responds` (`07-01`); `retrying up to 50 times in float` (`07-05`); `dense cosine similarity automatically zeros out other tenants` / `RRF works on unsplit 500-page PDFs` (`08-01`); `PostgreSQL cannot filter rows by tenant_id` / `score all 400,000 chunks with cross-encoder` (`08-05`); `str breaks JSON-RPC 2.0` (`09-05`); `unlimited rate limits` (`10-01`).
- **Substituição recomendada:** Usar armadilhas reais (`Decimal(0.10)` vs. `Decimal('0.10')`, `ThreadPoolExecutor(8)` para CSV CPU-bound, aumentar `Semaphore` para `5000`, timeout global único cobrindo retries, break-evens entre HNSW pre-filter vs. particionamento por tenant e orçamento p95 top-30 vs. top-200 no cross-encoder).

### `P2-2` — Vazamento por Quantidade de Opções, Comprimento de Texto & Buzzwords
- **Poucas opções & `multi_select` trivial:** `05-05` (q2, q3) e `07-05` (q2) têm apenas **2 opções**; `03-01` (q2, q3), `03-04` (q-write-heavy-indexes), `04-01` (q3), `05-01` (q3) e `05-05` (q4) usam `multi_select` com **3 opções e 2 corretas**, tornando a eliminação mecânica.
- **Sinalização por tamanho & eco:** Em Track 3 (`07-01..10-01`), alternativas corretas têm **2–3x mais texto** que os distratores e repetem termos exatos de `concept.md` (`ConfigDict(extra='forbid')`, `CLOSED -> OPEN -> HALF_OPEN`, `CallerContext`, `WorkerTaskDTO`). Em `00-06`, `q-footguns` repete literalmente os 3 bullets de `00-06/concept.md`.

### `P2-3` — Desalinhamentos Conceito ↔ Quiz e Diffs Irreais
- `01-05` (`PR_REVIEW`): `codeDiff` coloca `return {"secret_used": settings.api_key.get_secret_value(), "orm": raw_orm}` **dentro** de `def test_settle_invoice(mock_tax):`, misturando código de produção no corpo de um teste pytest.
- `00-01/concept.md`: Promete PEP 695 no título da seção 3 sem mostrar sintaxe PEP 695.
- `03-01`: `q2-explain-index` cobra mecânica de `EXPLAIN (ANALYZE, BUFFERS)` não ensinada em `03-01/concept.md`; `03-01` (`q3`) e `06-01` (`q2`) empacotam tópicos não relacionados na mesma questão.
- `03-04/concept.md`: Cita HOT updates sem explicar páginas de heap / colunas indexadas.

### `P2-4` — Ausência de Checkpoints Não-Codificados em M04 e M10
- **M04** não possui `PR_REVIEW` nem `TRADE_OFF_QUIZ` (`04-06` é `WRITE_THE_TEST`).
- **M10** não possui `PR_REVIEW` nem `TRADE_OFF_QUIZ` — faltando um checkpoint formal sobre quando multi-agent piora latência/custo vs. single-agent, bugs de idempotência em resume HITL e gaming de eval gates.

### `P2-5` — Defeito Sintético em `WRITE_THE_TEST` (`04-06`)
- `04-06` modela vazamento de contexto usando um dicionário global artificial `leaked_worker_trace` em vez de vazamento real de `ContextVar`, e o handler "corrigido" de exceções não tratadas emite `'instance': 'unknown'` quando o request não tem header porque o `ContextVar` já sofreu reset.

### `P2-6` — Recomendações Diretas para o Overhaul de UX/UI do `AssessmentWorkspace`
1. **Padronização estrutural de quizzes:** Mínimo de **4 opções** em todo MCQ/`multi_select`, comprimento balanceado entre corretas e distratores (±20%), remoção de contagens triviais `3-opções/2-corretas` e ofuscação de buzzwords literais de `concept.md`.
2. **`PR_REVIEW` com anotação interativa de diff (Line-Pinning):** Nos estágios `00-06`, `01-05`, `07-05`, `09-05` (e idealmente em `06-06`/novo `PR_REVIEW` de M04/M10), permitir que o aluno clique diretamente nas linhas suspeitas do diff e selecione a classe de risco antes de revelar as alternativas.
3. **Cards de Telemetria & Break-Even no `TRADE_OFF_QUIZ`:** Em `02-05`, `03-04`, `05-05` e `08-05`, exibir um painel fixo de restrições (`RAM 512MB`, `Exit 137`, `p95 <= 120ms`, `400k chunks`, `QPS`) ao lado de opções plausíveis com comparações quantitativas e um drawer pós-resposta de **"Why / Blast Radius"**.
4. **Fluxo em Duas Fases para `BUG_HUNT` e `WRITE_THE_TEST` (`04-06`, `06-06`, `08-06`, `09-06`, `10-06`):** Separar a etapa de **Triage de Incidentes (`incident.log` / `pr_notes.md`)** da etapa de edição de código: o aluno registra sua hipótese de causa-raiz primeiro (sem spoilers em `concept.md`), liberando hints socráticos sob demanda apenas se falhar na reprodução inicial.
5. **Rastreabilidade Pós-Resposta ("Concept Anchor"):** Vincular cada explicação `why` à seção exata de `concept.md`, garantindo em CI de currículo que nenhum quiz cobre conteúdo ausente do `concept.md` (`03-01` `EXPLAIN BUFFERS`, `00-01` PEP 695) nem copie seus bullets literalmente (`00-06`).

---

## 5. Plano de Ação Recomendado (Concrete Recommended Next Action Plan)

### Fase A — Hotfixes P0 (Bloqueantes de Correção, Segurança & Alinhamento de Contratos)
1. **Unificar a política de Confused Deputy (`09 -> 10-07`):** Atualizar `10-07` (`starter/mcp_tools.py`, `concept.md`, `tests/test_governed_triage.py`) para remover `tenant_id` dos schemas de entrada das tools e derivar o tenant exclusivamente de `CallerContext`, alinhando-o ao princípio ensinado em M09.
2. **Corrigir vulnerabilidades e inconsistências em M06 (`06-05`, `06-06`, `06-07`):**
   - Escopar `GET /artifacts/{file_path:path}` por `tenant_id` em `06-06/solution/app.py`.
   - Bloquear YAML alias bombs antes/durante parsing seguro em `06-05`.
   - Substituir `str(exc)` por mensagens sanitizadas nas respostas HTTP 400 e passar IP validado/pinado ao fetcher em `06-06`/`06-07`.
   - Alinhar regra de `X-API-Key` em `06-07` (`concept.md` vs. `solution/auth.py`), remover referência a `BlockedTargetError` em `06-07/hints.yaml:8`, e documentar `isinstance(addr, ipaddress.IPv6Address)` em `06-06/concept.md`.
3. **Fechar contratos quebrados de código e testes em M0–M2 (`00-02`, `00-05`, `00-07`, `01-02`, `01-06`, `01-07`, `02-02`, `02-04`, `02-07`):**
   - `00-05`: Implementar e testar timing context manager (ou remover promessa de `lesson.yaml`) + testar limpeza de `.tmp` em falha de `atomic_write_text`.
   - `01-02` & `01-07`: Adicionar asserções AST/inspeção verificando `if TYPE_CHECKING:` em `ports.py`, decidir escopo `src/`/`pyproject.toml` de `01-02`, testar comando `'usage'` e bounds de `tax_rate` em `01-07`.
   - `01-06`: Explicitar em `concept.md` remoção de `_LEDGER`/`dump_legacy_ledger()`, assinatura pública de `default_utc_clock` e regra de `customer_id`.
   - `00-02`/`00-07`/`02-02`: Completar testes de borda (`amount_str`, `override_rate`, `LedgerEntry`, `ThreadSafeCounter.value` sob lock, `tracemalloc.stop()`).
   - `02-04`/`02-07`: Mover `async with self._sem:` para dentro do loop de tentativas (fora do `await self.sleep_fn(...)`).
4. **Eliminar traps ocultos e bugs de contrato em M3–M5 & M8–M9 (`03-06`, `04-07`, `05-03`, `05-06`, `05-07`, `08-03..10-07`, `09-02`):**
   - `03-06`: Documentar em `concept.md` que `insert_v2_account` deve tolerar ausência pós-contração de `plan_tier` e explicitar regra de commits por lote não-vazio.
   - `04-07`: Documentar o schema exato do payload SSE em `concept.md` (ou testar via `json.loads` estrutural em `test_gateway.py`).
   - `05-06`: Alertar sobre `done_event.wait(timeout=...)` antes da checagem de shutdown; em `05-03`/`05-07`, trocar `except BaseException` por `except Exception`.
   - `09-02` & Track 3: Alinhar versão MCP citada vs. `PROTOCOL_VERSION`, validar schema em `register_tool` (ou documentar delegação ao handler) e padronizar nomes de falha/tokenização entre `08-04`, `08-06`, `08-07`, `10-05` e `10-07`.

### Fase B — Upgrade Pedagógico P1 (Cobertura de Mercado, Progressão & Hints)
1. **Des-spoilar `hints.yaml` e `concept.md` em ondas:**
   - Adotar o padrão validado nas simulações (`01-06`, `03-06`, `08-03`, `10-04`) para reescrever Hints 2–3 de M0–M2, M4–M6 e M7–M10 em formato socrático (sem blocos literais de implementação), além de remover enumeração prévia de bugs em `06-06`, `08-06`, `09-06` e `10-06`.
   - Converter `concept.md` de M7–M10 de pseudocódigo passo-a-passo para especificação comportamental de contrato + invariantes.
2. **Alinhar `BOSS` stages para síntese real:** Enriquecer `03-07` (query counter em `reserve_order`/`cancel_order`), `05-07` (reincorporar jitter/HMAC ou explicitar escopo), `07-07` (cache TTL multi-tenant), `09-07` (argument-injection guard) e `10-07` (restaurar `compute_groundedness` e `max_cost_regression_ratio` de `10-05`).
3. **Preencher lacunas de benchmark nos estágios existentes (ou estágios de extensão):**
   - M0–M2: `@contextmanager`, testes pytest reais com `@pytest.fixture`/`parametrize` em `01-04`, exercício prático de `ExceptionGroup`/`except*` em `02-03` e nota de `pytest-asyncio`.
   - M3–M6: Row-value keyset & index completo em `03-02`, correção da transição `03-05 -> 03-06`, assinatura 6-args em `03-03`, transição `04-02 -> 04-03`, jitter em `05-04`, dedup transacional em `05-04`, BFLA/JWT claims em M6.
   - M7–M10: Multi-trial `pass@k`/`pass^k` e trajectory eval em `10-05`/`10-07`, `isError: True` vs. erro JSON-RPC e detecção de poisoned tool metadata em `09-02`/`09-03`.

### Fase C — Reformulação P2 Alinhada ao `AssessmentWorkspace`
1. **Reescrever distratores de todos os 18+ estágios `BRIEFING`, `PR_REVIEW` e `TRADE_OFF_QUIZ`** aplicando a regra de 4+ opções equilibradas, sem strawmen e sem eco literal de `concept.md` (incluindo correção do `codeDiff` de `01-05` e alinhamento de `00-01`/`03-01`/`03-04`).
2. **Adicionar checkpoints avaliativos faltantes** em **M04** (SSE / `Depends(get_db)` trade-offs) e **M10** (multi-agent vs. single-agent / eval gaming `TRADE_OFF_QUIZ` ou `PR_REVIEW`).
3. **Implementar os novos padrões de UI no `AssessmentWorkspace`** (anotação de diff em `PR_REVIEW`, cards de telemetria no `TRADE_OFF_QUIZ`, triage em duas fases antes do editor em `BUG_HUNT`/`WRITE_THE_TEST`, e âncoras pós-resposta para `concept.md`).
