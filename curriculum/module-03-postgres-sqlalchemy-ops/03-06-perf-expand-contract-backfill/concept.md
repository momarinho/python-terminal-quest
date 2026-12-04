## Perf Budget: Expand-and-Contract Coexistence & Batched Backfill

In `03-05`, a single Alembic revision added a `NOT NULL` column, executed an unbounded `UPDATE`, and created an index directly—a workflow that only fits empty/dev tables or offline maintenance windows. In live production with rolling deployments, renaming/dropping columns or holding a single massive transaction breaks running `v1` pods, stalls writes under table/row locks, and spikes WAL/MVCC bloat. That is why zero-downtime rollouts replace single-migration DDL with **Expand-and-Contract**.

Inspect `migration_ops.py`. There are **no `# TODO` stubs**—the script works on tiny fixtures, but in production it breaks live v1/v2 pods during rolling deploys, locks the full table in one unbounded transaction, and skips contraction safety checks.

### Zero-Downtime Contract (`migration_ops.py`)

Preserve `MigrationSafetyError`, `setup_v1_schema`, `insert_v1_account`, and `read_v1_plan`, and fix the coexistence and migration functions:

1. **`expand_schema(engine: Engine) -> None`:**
   * Inspect columns via `inspect(engine).get_columns("billing_accounts")`.
   * If `tier_code` is missing, execute `ALTER TABLE billing_accounts ADD COLUMN tier_code TEXT` (nullable) while keeping `plan_tier` intact. Must be idempotent.

2. **Pod v2 Coexistence (`insert_v2_account` & `read_v2_tier`):**
   * `insert_v2_account(session: Session, email: str, tier_code: str) -> int`: Normalize `tier_code` (`strip().upper()`) and inspect the live `billing_accounts` columns (e.g., via `inspect(session.get_bind()).get_columns("billing_accounts")`):
     * **During coexistence** (while `plan_tier` still exists): dual-write `plan_tier` (lowercase) and `tier_code` (uppercase) and commit so both v1 and v2 pods can read the row.
     * **Post-contraction** (once `contract_schema` has dropped `plan_tier`): insert only `(email, tier_code)` (uppercase) and commit—tolerate the missing `plan_tier` column rather than failing with `OperationalError`.
     * Return the inserted `id`.
   * `read_v2_tier(session: Session, account_id: int) -> str`: Inspect columns similarly; read `COALESCE(tier_code, UPPER(plan_tier))` while `plan_tier` exists (so v2 pods read v1-written rows before backfill completes), or `tier_code` alone after contraction.

3. **`backfill_in_batches(session_factory: sessionmaker[Session], batch_size: int = 50) -> dict[str, int]`:**
   * Raise `ValueError` if `batch_size < 1`.
   * Loop in bounded transactions (`with session_factory() as session:`): select at most `batch_size` rows `WHERE tier_code IS NULL ORDER BY id LIMIT :limit`.
   * If the `SELECT` returns **no rows**, exit the loop immediately **without** running an `UPDATE` or calling `session.commit()` (so a trailing empty check produces `0` extra commits, and `0` pending rows returns `{"updated_rows": 0, "batches": 0}` with `0` commits).
   * For each non-empty batch, run a single batched `UPDATE` setting `tier_code = UPPER(plan_tier)` and call `session.commit()` once per batch (`commit_count == batches`).
   * Stay within SQL budget (`<= 2 * batches + 1` statements: each non-empty batch runs 1 `SELECT` + 1 batched `UPDATE`, plus at most 1 trailing empty `SELECT`; no per-row `SELECT`/`UPDATE` loops). Return `{"updated_rows": int, "batches": int}`.

4. **`contract_schema(engine: Engine, session_factory: sessionmaker[Session]) -> None`:**
   * Raise `MigrationSafetyError` if `SELECT COUNT(*) FROM billing_accounts WHERE tier_code IS NULL` is `> 0`.
   * If `plan_tier` still exists, atomically rebuild `billing_accounts` (`id INTEGER PRIMARY KEY AUTOINCREMENT`, `email TEXT NOT NULL UNIQUE`, `tier_code TEXT NOT NULL`) inside `engine.begin()` and drop `plan_tier`.
