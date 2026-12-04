## Concept: OWASP API7 — Server-Side Request Forgery (SSRF) Defense

Allowing users to submit webhook URLs, avatar links, or PDF importers turns your backend into an internal network proxy unless you validate **the resolved destination IP** rather than just checking `"localhost" not in url`. Attackers routinely bypass hostname blacklists via `http://169.254.169.254`, `https://evil.com@127.0.0.1`, DNS records resolving to `::ffff:127.0.0.1`, or `302` redirects pointing at cloud metadata.

### Exact Specifications (`ssrf_guard.py`)
- `class BlockedTargetError(ValueError):` raised on any blocked/invalid target or redirect violation.
- `@dataclass(frozen=True) class ValidatedTarget`: fields `url: str`, `host: str`, `port: int`, `resolved_ips: tuple[str, ...]`.
- `validate_outbound_url(url: str, resolver: Callable[[str], list[str]], *, allow_http: bool = False) -> ValidatedTarget`:
  - Parse `url.strip()` with `urllib.parse.urlsplit`.
  - Allow `"https"` (and `"http"` only when `allow_http=True`); reject other schemes (`file`, `ftp`, etc.) with `BlockedTargetError`.
  - Reject missing `hostname`, or non-None `username`/`password` (`https://ok.com@127.0.0.1`), with `BlockedTargetError`.
  - Call `resolver(hostname)`. Reject empty result lists or unparseable IP strings with `BlockedTargetError`.
  - For **every** resolved IP string: guard `isinstance(addr, ipaddress.IPv6Address)` before unwrapping IPv4-mapped IPv6 (`addr.ipv4_mapped`) and raise `BlockedTargetError` if `is_private`, `is_loopback`, `is_link_local`, `is_multicast`, `is_reserved`, or `is_unspecified`.
  - Default `port` is `80` for `"http"` and `443` for `"https"` if omitted. Return `ValidatedTarget(url=url.strip(), host=hostname.lower(), port=port, resolved_ips=tuple(resolved))`.
- `resolve_redirect_chain(start_url: str, fetcher: Callable[[str], tuple[int, str | None]], resolver: Callable[[str], list[str]], *, allow_http: bool = False, max_redirects: int = 3) -> ValidatedTarget`:
  - Validate `start_url` first with `validate_outbound_url`.
  - Call `fetcher(current.url) -> (status_code, location)`.
  - While `status_code in {301, 302, 303, 307, 308}`:
    - If redirects followed already equals `max_redirects`, raise `BlockedTargetError("Maximum redirect hops exceeded")`.
    - Require non-blank `location`; resolve relative locations via `urljoin(current.url, location)` and re-run `validate_outbound_url` on the next hop **before** calling `fetcher` on it!
  - Return the final `ValidatedTarget`.
