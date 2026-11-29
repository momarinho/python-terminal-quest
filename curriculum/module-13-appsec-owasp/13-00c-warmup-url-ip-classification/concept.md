## Beginner Warm-Up 3: Parsing URLs & Classifying IPs (`urlsplit` + `ipaddress`)

Before writing a full SSRF blocker, learn two pitfalls attackers love:
1. URLs containing embedded userinfo (`https://trusted.com@127.0.0.1/`) trick naive string checks. `urllib.parse.urlsplit` separates `hostname`, `scheme`, `username`, and `password` reliably.
2. An IPv6 address like `"::ffff:169.254.169.254"` wraps an IPv4 metadata IP, and `.is_private` on the wrapper returns `False` unless you inspect `.ipv4_mapped`!

### Analogous Example: Endpoint Inspector & Network Classifier
```python
import ipaddress
from urllib.parse import urlsplit

def inspect_endpoint_scheme(endpoint: str) -> tuple[str, str]:
    parts = urlsplit(endpoint.strip())
    if not parts.hostname:
        raise ValueError("Missing endpoint host")
    return parts.scheme.lower(), parts.hostname.lower()

def classify_address(raw_ip: str) -> str:
    addr = ipaddress.ip_address(raw_ip.strip())
    core = addr.ipv4_mapped or addr if isinstance(addr, ipaddress.IPv6Address) else addr
    if core.is_loopback:
        return "loopback"
    if core.is_private or core.is_link_local:
        return "internal"
    return "public"
```

### Required Contracts (`warmup.py`)
- `parse_https_host(url: str) -> str`: Parse `url.strip()` with `urlsplit`. Require `scheme == "https"`, non-empty `hostname`, and no `username` or `password`; raise `ValueError` otherwise. Return lowercase `hostname`.
- `is_restricted_ip(ip_str: str) -> bool`: Parse `ip_str.strip()` with `ipaddress.ip_address` (raises `ValueError` on invalid IP). Unwrap `.ipv4_mapped` if `IPv6Address`. Return `True` if `is_private`, `is_loopback`, `is_link_local`, `is_multicast`, `is_reserved`, or `is_unspecified`.
