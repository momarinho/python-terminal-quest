import pytest
from ssrf_guard import BlockedTargetError, resolve_redirect_chain, validate_outbound_url


def _fake_resolver(host: str) -> list[str]:
    table = {
        "hooks.partner.com": ["93.184.216.34"],
        "cdn.partner.com": ["93.184.216.35"],
        "internal.corp": ["10.0.12.4"],
        "metadata.evil": ["::ffff:169.254.169.254"],
        "loopback6.evil": ["::1"],
        "empty.invalid": [],
    }
    return table.get(host, [])


def test_validate_outbound_url_allows_public_https_and_rejects_ssrf() -> None:
    target = validate_outbound_url("https://hooks.partner.com/events", _fake_resolver)
    assert target.host == "hooks.partner.com"
    assert target.port == 443
    assert target.resolved_ips == ("93.184.216.34",)

    for blocked in (
        "http://hooks.partner.com/events",
        "file:///etc/passwd",
        "https://hooks.partner.com@internal.corp/admin",
        "https://internal.corp/metrics",
        "https://metadata.evil/latest/meta-data/",
        "https://loopback6.evil/",
        "https://empty.invalid/",
    ):
        with pytest.raises(BlockedTargetError):
            validate_outbound_url(blocked, _fake_resolver)


def test_redirect_chain_blocks_redirect_into_internal_ip_before_fetching() -> None:
    fetched: list[str] = []

    def fetcher(url: str) -> tuple[int, str | None]:
        fetched.append(url)
        if url.startswith("https://hooks.partner.com"):
            return 302, "https://metadata.evil/latest/meta-data/"
        return 200, None

    with pytest.raises(BlockedTargetError):
        resolve_redirect_chain("https://hooks.partner.com/start", fetcher, _fake_resolver)
    assert fetched == ["https://hooks.partner.com/start"]


def test_redirect_chain_enforces_max_redirects_and_allows_safe_hop() -> None:
    def ok_fetcher(url: str) -> tuple[int, str | None]:
        if url == "https://hooks.partner.com/v1":
            return 301, "https://cdn.partner.com/v2"
        return 200, None

    final = resolve_redirect_chain("https://hooks.partner.com/v1", ok_fetcher, _fake_resolver)
    assert final.host == "cdn.partner.com"

    def loop_fetcher(_url: str) -> tuple[int, str | None]:
        return 302, "https://cdn.partner.com/loop"

    with pytest.raises(BlockedTargetError):
        resolve_redirect_chain(
            "https://hooks.partner.com/v1", loop_fetcher, _fake_resolver, max_redirects=2
        )
