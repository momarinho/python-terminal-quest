## Perf Budget: Expand-and-Contract Coexistence & Batched Backfill

Inspect `migration_ops.py`. There are **no `# TODO` stubs**—the script works on tiny fixtures, but in production it breaks live v1/v2 pods during rolling deploys, locks the full table in one unbounded transaction, and skips contraction safety checks.

### Zero-Downtime Contract (`migration_ops.py`)

Preserve `MigrationSafetyError`, `setup_v1_schema`, `insert_v1_account`, and `read_v1_plan`, and fix the coexistence and migration functions:

1. **`expand_schema(engine: Engine) -> None`:**
   * Inspect columns via `inspect(engine).get_columns("billing_accounts")`.
   * If `tier_code` is missing, execute `ALTER TABLE billing_accounts ADD COLUMN tier_code TEXT` (nullable) while keeping `plan_tier` intact. Must be idempotent.

2. **Pod v2 Coexistence (`insert_v2_account` & `read_v2_tier`):**
   * `insert_v2_account(session: Session, email: str, tier_code: str) -> int`: During the coexistence window, dual-write `plan_tier` (lowercase) and `tier_code` (uppercase) and commit so both v1 and v2 pods can read the row, returning the inserted `id`.
   * `read_v2_tier(session: Session, account_id: int) -> str`: Read `COALESCE(tier_code, UPPER(plan_tier))` (or `tier_code` after contraction when `plan_tier` is dropped) so v2 pods read v1-written rows seamlessly before backfill completes.

3. **`backfill_in_batches(session_factory: sessionmaker[Session], batch_size: int = 50) -> dict[str, int]`:**
   * Raise `ValueError` if `batch_size < 1`.
   * Loop in bounded transactions (`with session_factory() as session:`): select at most `batch_size` rows `WHERE tier_code IS NULL ORDER BY id LIMIT :limit`, batch-update `tier_code = UPPER(plan_tier)`, and `session.commit()`.
   * Stay within SQL budget (`<= 2 * batches + 1` statements, no per-row `SELECT`/`UPDATE` loops). Return `{"updated_rows": int, "batches": int}`.

4. **`contract_schema(engine: Engine, session_factory: sessionmaker[Session]) -> None`:**
   * Raise `MigrationSafetyError` if `SELECT COUNT(*) FROM billing_accounts WHERE tier_code IS NULL` is `> 0`.
   * If `plan_tier` still exists, atomically rebuild `billing_accounts` (`id INTEGER PRIMARY KEY AUTOINCREMENT`, `email TEXT NOT NULL UNIQUE`, `tier_code TEXT NOT NULL`) inside `engine.begin()` and drop `plan_tier`.
