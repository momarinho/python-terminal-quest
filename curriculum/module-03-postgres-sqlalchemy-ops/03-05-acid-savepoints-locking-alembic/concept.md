## ACID Savepoints, Optimistic Locking & Alembic Migrations

Production data mutations must survive partial sub-operation failures, detect concurrent lost updates without holding long locks, and evolve schemas reversibly via versioned migrations.

### Part 1: Optimistic Models (`models.py`)

* `Wallet` (`__tablename__ = "wallets"`): `id`, `owner_name`, `balance_cents`, `tier` (default `"standard"`), and `version: Mapped[int]`. Enable SQLAlchemy optimistic concurrency control with `__mapper_args__ = {"version_id_col": version}`.
* `AuditEntry` (`__tablename__ = "audit_entries"`): `id`, `wallet_id`, `note` (`String(120)`, `nullable=False`).

### Part 2: Savepoints & Concurrency Control (`service.py`)

1. **Exceptions:** `WalletConflictError(Exception)` and `InsufficientFundsError(Exception)`.
2. **`credit_with_optional_audit(session, wallet_id, amount_cents, audit_note) -> bool`:**
   * Validate `amount_cents > 0` (`ValueError`) and load `Wallet` (`ValueError` if missing). Increment `wallet.balance_cents += amount_cents`.
   * Attempt to insert `AuditEntry(wallet_id=wallet_id, note=audit_note)` and `session.flush()` inside `with session.begin_nested():`. Catch `IntegrityError` to roll back *only* the savepoint and return `False`, keeping the outer credit intact; return `True` if saved.
3. **`update_wallet_stale_safe(session, wallet, delta_cents) -> int`:**
   * Reject negative resulting balance with `InsufficientFundsError` before flushing.
   * Apply `delta_cents`, call `session.flush()`, catch `StaleDataError` and raise `WalletConflictError`, returning the updated `wallet.balance_cents`.
4. **`transfer_wallets_atomic(session, from_id, to_id, amount_cents) -> tuple[int, int]`:**
   * Validate `amount_cents > 0` and `from_id != to_id` (`ValueError`). Load both wallets (`ValueError` if either missing). Raise `InsufficientFundsError` if source balance `< amount_cents`. Move funds, flush catching `StaleDataError -> WalletConflictError`, and return `(src.balance_cents, dst.balance_cents)`.

### Part 3: Reversible Alembic Migration (`migrations/versions/0002_add_tier_and_index.py`)

* `upgrade()`: Add non-null `tier` (`sa.String(32)`, `server_default="standard"`) to `wallets`, backfill `UPDATE wallets SET tier = 'vip' WHERE owner_name LIKE 'vip-%'`, and create index `idx_wallets_tier_owner` on `["tier", "owner_name"]`.
* `downgrade()`: Drop `idx_wallets_tier_owner` and drop column `tier` in reverse order.

> **Why single-migration DDL only fits empty/dev tables or maintenance windows:** Here we practice basic reversible `upgrade()`/`downgrade()` mechanics on a small table. On a large live production table serving concurrent rolling deploys, putting a full-table `UPDATE` and a plain `CREATE INDEX` (without PostgreSQL `CONCURRENTLY`) inside one migration locks rows for the entire backfill, bloats MVCC dead tuples/WAL, acquires a `SHARE` lock that blocks writes during index creation, and risks breaking old/new application pods during rollout. Stage `03-06` solves those live-production hazards using **Expand-and-Contract** with bounded-batch backfills.
