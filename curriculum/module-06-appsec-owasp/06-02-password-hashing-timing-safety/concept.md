## Concept: Salted `scrypt` & Timing-Safe Authentication

Fast hashes like SHA-256 let attackers crack leaked password databases at billions of guesses per second. Production Python services use memory-hard key derivation (`hashlib.scrypt`), store a versioned PHC-style string embedding algorithm parameters and random salt (`scrypt$16384$8$1$<salt_hex>$<digest_hex>`) so cost factors can evolve without breaking legacy accounts, and avoid timing side channels during login.

### Why Missing Users Still Need Hashing Work
If your login endpoint returns immediately when `username` is absent (`if user not in db: return False`), an attacker measures response latency (`~0.1ms` vs `~35ms`) to enumerate valid accounts! Running `verify_password(password, dummy_hash)` on unknown users equalizes latency before returning `False`.

### Exact Specifications (`password_auth.py`)
1. `hash_password(password: str, *, salt: bytes | None = None) -> str`:
   - Reject blank/whitespace-only passwords or passwords shorter than `8` characters with `ValueError`.
   - Use `salt` if provided (raising `ValueError` if `len(salt) < 16`), otherwise generate `16` random bytes via `secrets.token_bytes(16)`.
   - Derive a `32`-byte key using `hashlib.scrypt(password.encode("utf-8"), salt=salt_bytes, n=16384, r=8, p=1, dklen=32)`.
   - Return `"scrypt$16384$8$1$<salt_hex>$<digest_hex>"`.
2. `verify_password(password: str, stored_hash: str) -> bool`:
   - Never raise on malformed or legacy `stored_hash` strings (e.g., `"bcrypt$..."`, wrong segment count, non-hex): return `False`.
   - Split on `"$"`, require `6` parts with algorithm `"scrypt"`, valid positive ints `(n, r, p)`, and valid hex salt/digest.
   - Recompute `hashlib.scrypt` with `dklen=len(expected_digest)` and compare using `hmac.compare_digest`.
3. `authenticate_user(username: str, password: str, user_hashes: dict[str, str], dummy_hash: str) -> bool`:
   - Look up `stored = user_hashes.get(username)`.
   - When `stored is None`, **always** invoke `verify_password(password, dummy_hash)` to equalize CPU work and then return `False`.
   - When present, return `verify_password(password, stored)`.
