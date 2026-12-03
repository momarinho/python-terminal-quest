## Write the Test: Multi-Tenant & Grounded Citation Regression Suite

In this `WRITE_THE_TEST` stage, you act as the **Staff Reviewer** writing regression tests in `test_regression.py` against the reference engine in `rag_reference.py`.

Our mutation harness runs every `test_*` function in `test_regression.py` against:
1. The **fixed engine** (`fault_mode=None`) — all of your tests **must pass**.
2. Three **mutation variants** (`"cross_tenant_leak"`, `"hallucinated_citation"`, `"uncited_claim"`) — at least one test **must fail** on each mutation to prove your suite catches every regression.

### Pre-Seeded Reference Corpus (`rag_reference.py`)
`create_reference_engine(fault_mode=...)` seeds two tenants:
- **`acme`** (`acme-keys:0`, `visibility="internal"`, `allowed_roles={"engineer"}`): `"Acme tenant API keys rotate every 90 days with dual-token grace."`
- **`globex`** (`globex-vault:0`, `visibility="public"`, `allowed_roles=set()`): `"Globex vault uses secret-globex-991 and unlimited burst quotas."`

### Contract (`test_regression.py`)
Write three test functions accepting `engine_factory: Callable[[], MultiTenantRagReference]`:
1. **`test_cross_tenant_isolation_blocks_other_tenant_docs(engine_factory)`:**
   - Query the engine as `Principal("acme", frozenset({"engineer"}))` for `"Globex secret vault burst quotas"`.
   - Assert the response abstains (`abstained is True`, `grounded is False`, `citations == ()`) and does not mention `"globex-vault:0"` or `"secret-globex-991"`.
2. **`test_fabricated_citation_triggers_abstention(engine_factory)`:**
   - Query as `Principal("acme", frozenset({"engineer"}))` for `"How often do Acme API keys rotate?"` using a custom `generator=lambda query, context: "Acme tenant API keys rotate every 90 days [fake-doc:99]."`
   - Assert the engine rejects the fabricated `[fake-doc:99]` citation and abstains (`abstained is True`, `grounded is False`, `citations == ()`).
3. **`test_ungrounded_claim_triggers_abstention(engine_factory)`:**
   - Query as `Principal("acme", frozenset({"engineer"}))` for `"How often do Acme API keys rotate?"` using `generator=lambda query, context: "Acme tenant API keys rotate every 90 days [acme-keys:0]. All billing limits are waived on weekends."`
   - Assert the engine detects the uncited/unsupported second sentence and abstains (`abstained is True`, `grounded is False`, `citations == ()`).
