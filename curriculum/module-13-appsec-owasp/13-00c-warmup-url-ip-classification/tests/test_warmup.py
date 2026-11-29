import pytest
from warmup import is_restricted_ip, parse_https_host


def test_parse_https_host_valid_and_rejects_bypasses() -> None:
    assert parse_https_host("https://API.Partner.com/webhooks") == "api.partner.com"
    for bad in ("http://example.com", "https://trusted.com@127.0.0.1/hook", "https:///missing"):
        with pytest.raises(ValueError):
            parse_https_host(bad)


def test_is_restricted_ip_catches_ipv4_mapped_ipv6_and_metadata() -> None:
    assert is_restricted_ip("127.0.0.1") is True
    assert is_restricted_ip("169.254.169.254") is True
    assert is_restricted_ip("::ffff:127.0.0.1") is True
    assert is_restricted_ip("::ffff:169.254.169.254") is True
    assert is_restricted_ip("93.184.216.34") is False


def test_is_restricted_ip_invalid_raises() -> None:
    with pytest.raises(ValueError):
        is_restricted_ip("not-an-ip")
