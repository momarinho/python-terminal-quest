## Fast-Track: Lazy Generators, `pathlib.Path` & Same-FS `os.replace`

Loading multi-gigabyte logs into a Python `list` wastes RAM, and writing directly with `path.write_text(...)` leaves half-written corrupted JSON/config files if a process crashes mid-write.

### Contract (`io_tools.py`)
1. **`stream_parsed_amounts(lines: Iterable[str]) -> Iterator[tuple[str, Decimal]]`:**
   * Lazily `yield` `(account_id, Decimal(amount_str))` one item at a time without materializing an intermediate list.
   * Skip blank lines and `#` comment lines; split valid lines on `","` (`account_id,amount_str`), strip whitespace, and skip entries whose `account_id` is blank or whose `Decimal` amount is invalid (`InvalidOperation`) or `<= 0`.

2. **`atomic_write_text(target: Path, content: str) -> None`:**
   * Ensure `target.parent.mkdir(parents=True, exist_ok=True)`.
   * Create a temporary file **in `target.parent`** (`tempfile.NamedTemporaryFile(..., dir=target.parent, delete=False, encoding="utf-8")`) so it stays on the same filesystem/mount, write `content`, `flush()`, `os.fsync(f.fileno())`, then atomically swap via `os.replace(tmp_path, target)`.
   * If writing fails before `os.replace`, unlink the orphan temp file cleanly and re-raise.
