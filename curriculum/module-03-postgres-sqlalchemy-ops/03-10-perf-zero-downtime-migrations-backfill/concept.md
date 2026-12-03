## Perf Budget: Zero-Downtime Expand-Contract Migrations & Batched Backfill

Inspect `migration_ops.py`. There are **no `# TODO` stubs**—the script migrates rows functionally in small dev fixtures, but in production it triggers an outage and long table locks:

1. **Immediate Destructive Drop (`expand_schema`):** Replacing `plan_tier` with `tier_code` immediately breaks v1 application pods that are still running during a rolling deploy.
2. **Unbounded Backfill Lock (`backfill_in_batches`):** Updating the entire table in one transaction ignores `batch_size`, holds row locks for the whole dataset, and wastes work on retries.
3. **Unsafe Contraction (`contract_schema`):** Dropping `plan_tier` without verifying `tier_code IS NULL` count `== 0` permanently loses data for late v1 writes.

### Zero-Downtime Contract (`migration_ops.py`)
Preserve `setup_v1_schema`, `insert_v1_account`, `read_v1_plan`, and `MigrationSafetyError`, and fix the 3 lifecycle functions:

1. **`expand_schema(engine: Engine) -> None`:**
   * Inspect existing columns (`inspect(engine).get_columns("billing_accounts")`).
   * If `tier_code` does not exist yet, execute `ALTER TABLE billing_accounts ADD COLUMN tier_code TEXT` (nullable) while keeping `plan_tier` intact so v1 readers/writers keep succeeding.
   * Must be idempotent when called repeatedly.

2. **`backfill_in_batches(session_factory: sessionmaker[Session], batch_size: int = 50) -> dict[str, int]`:**
   * Raise `ValueError` if `batch_size < 1`.
   * Loop in bounded batches: in each transaction (`with session_factory() as session:`), fetch at most `batch_size` rows `WHERE tier_code IS NULL ORDER BY id LIMIT :limit`.
   * If none remain, stop; otherwise update only that batch's `tier_code` to `str(plan_tier).upper()` and `session.commit()`.
   * Return `{"updated_rows": total_updated, "batches": batch_count}` (calling again when clean returns `{"updated_rows": 0, "batches": 0}`).

3. **`contract_schema(engine: Engine, session_factory: sessionmaker[Session]) -> None`:**
   * Verify `SELECT COUNT(*) FROM billing_accounts WHERE tier_code IS NULL` is `0`; otherwise raise `MigrationSafetyError`.
   * If `plan_tier` still exists, rebuild `billing_accounts` cleanly (`id INTEGER PRIMARY KEY AUTOINCREMENT`, `email TEXT NOT NULL UNIQUE`, `tier_code TEXT NOT NULL`) inside `engine.begin()`, copying all rows and dropping `plan_tier` atomically.
