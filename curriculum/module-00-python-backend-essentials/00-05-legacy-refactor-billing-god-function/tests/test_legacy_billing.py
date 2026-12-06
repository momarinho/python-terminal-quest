from datetime import UTC, datetime
from decimal import Decimal

import legacy_billing
import pytest
from legacy_billing import BillingError, process_legacy_invoice


def test_characterization_legacy_invoice_behavior() -> None:
    res = process_legacy_invoice("  acme-corp ", "100.00", "welcome10")
    assert res["customer_id"] == "acme-corp"
    assert res["subtotal"] == Decimal("100.00")
    assert res["discount"] == Decimal("10.00")
    assert res["total"] == Decimal("90.00")
    assert res["promo"] == "WELCOME10"
    assert res["receipt"] == "acme-corp | total=90.00 | promo=WELCOME10"

    plain = process_legacy_invoice("beta", "42.50")
    assert plain["total"] == Decimal("42.50")
    assert plain["promo"] == "NONE"

    with pytest.raises(BillingError):
        process_legacy_invoice(" ", "10.00")
    with pytest.raises(BillingError):
        process_legacy_invoice("acme", "bad-amount")
    with pytest.raises(BillingError):
        process_legacy_invoice("acme", "10.00", "BOGUS")


def test_decoupled_service_clock_and_repository_isolation() -> None:
    from legacy_billing import BillingService, InMemoryInvoiceRepository

    fixed_time = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
    repo_a = InMemoryInvoiceRepository()
    repo_b = InMemoryInvoiceRepository()

    svc_a = BillingService(repo=repo_a, clock=lambda: fixed_time)
    svc_b = BillingService(repo=repo_b, clock=lambda: fixed_time)

    rec = svc_a.process_invoice("tenant-1", "200.00", "VIP20")
    assert rec["total"] == Decimal("160.00")
    assert rec["recorded_at"] == fixed_time.isoformat()

    # Mutating returned record must NOT corrupt persisted repository state
    rec["total"] = Decimal("0.00")
    rec_b = svc_b.process_invoice("tenant-1", "10.00")
    assert rec_b["total"] == Decimal("10.00")
    stored_a = repo_a.list_by_customer("tenant-1")
    stored_b = repo_b.list_by_customer("tenant-1")
    assert len(stored_a) == 1
    assert stored_a[0]["total"] == Decimal("160.00")
    assert len(stored_b) == 1
    assert stored_b[0]["total"] == Decimal("10.00")

    # Facade supports explicit repo/clock injection without module-global state
    injected_repo = InMemoryInvoiceRepository()
    fac = process_legacy_invoice(
        "tenant-2",
        "50.00",
        clock=lambda: fixed_time,
        repo=injected_repo,
    )
    assert fac["recorded_at"] == fixed_time.isoformat()
    assert len(injected_repo.list_by_customer("tenant-2")) == 1
    assert len(injected_repo.list_by_customer("  tenant-2 ")) == 1
    assert not hasattr(legacy_billing, "_LEDGER")
    assert not hasattr(legacy_billing, "dump_legacy_ledger")
