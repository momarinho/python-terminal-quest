## Essential Python: Lazy Generators, Context Managers, `pathlib.Path` & Same-FS `os.replace`

Loading multi-gigabyte logs into a Python `list` wastes RAM, manual timing blocks leak or skip cleanup when exceptions occur, and writing directly with `path.write_text(...)` leaves half-written corrupted JSON/config files if a process crashes mid-write.

### Mental Model: `@contextmanager` vs. `__enter__` / `__exit__`
Python's `with` statement binds any object implementing `__enter__` (setup + returned target) and `__exit__(exc_type, exc_val, exc_tb)` (teardown, returning falsy to propagate exceptions). `@contextmanager` turns a single-`yield` generator into that protocol: code before `yield` runs in `__enter__`, the yielded value becomes the `as` target, and code in `finally` runs in `__exit__` whether the block succeeds or raises.

### Contract (`io_tools.py`)
1. **`stream_parsed_amounts(lines: Iterable[str]) -> Iterator[tuple[str, Decimal]]`:**
   * Lazily `yield` `(account_id, Decimal(amount_str))` one item at a time without materializing an intermediate list.
   * Skip blank lines, `#` comment lines, and lines without `","`; split valid lines once on `","` (`account_id,amount_str`), strip whitespace, and skip entries whose `account_id` is blank or whose `Decimal` amount is invalid (`InvalidOperation`) or `<= 0`.

2. **`timed_scope(on_complete: Callable[[float], None] | None = None, *, clock: Callable[[], float] = time.perf_counter) -> Iterator[dict[str, float]]`:**
   * Decorate with `@contextmanager` from `contextlib` so callers get a reusable context manager returning a fresh `{"elapsed_seconds": 0.0}` dict per `with` entry.
   * Record `start = clock()` on entry; in `finally`, compute `elapsed = max(0.0, clock() - start)`, update `metrics["elapsed_seconds"]` in place, and invoke `on_complete(elapsed)` if `on_complete is not None`—even when the `with`-block raises an exception (without suppressing it).

3. **`atomic_write_text(target: Path, content: str) -> None`:**
   * Ensure `target.parent.mkdir(parents=True, exist_ok=True)`.
   * Create a temporary file **in `target.parent`** (`tempfile.NamedTemporaryFile(..., dir=target.parent, delete=False, encoding="utf-8")`) so it stays on the same filesystem/mount, write `content`, `flush()`, `os.fsync(f.fileno())`, then atomically swap via `os.replace(tmp_path, target)`.
   * If writing or replacing fails, unlink the orphan temp file cleanly and re-raise.
