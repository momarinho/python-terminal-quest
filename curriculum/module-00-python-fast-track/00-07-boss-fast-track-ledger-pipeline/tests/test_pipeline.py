import json
from decimal import InvalidOperation
from pathlib import Path

import pytest
from pipeline import LedgerError, run_ledger_pipeline


class SpyNotifier:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def notify(self, message: str) -> None:
        self.messages.append(message)


def test_ledger_pipeline_exact_decimal_and_atomic_output(tmp_path: Path) -> None:
    csv_data = "account,amount\nacme,0.10\nbeta,12.345\nacme,0.20\n"
    out_file = tmp_path / "reports" / "summary.json"
    spy = SpyNotifier()

    summary = run_ledger_pipeline(csv_data, out_file, notifier=spy)
    assert summary == {
        "count": 3,
        "total": "12.65",
        "by_account": {"acme": "0.30", "beta": "12.35"},
    }
    assert json.loads(out_file.read_text(encoding="utf-8")) == summary
    assert spy.messages == ["processed=3 total=12.65"]
    assert [p.name for p in out_file.parent.iterdir()] == ["summary.json"]


def test_ledger_pipeline_rejects_bad_rows_with_chained_error(tmp_path: Path) -> None:
    out_file = tmp_path / "summary.json"
    with pytest.raises(LedgerError) as exc_info:
        run_ledger_pipeline("account,amount\nacme,oops\n", out_file)
    assert isinstance(exc_info.value.__cause__, InvalidOperation)

    with pytest.raises(LedgerError):
        run_ledger_pipeline("account,amount\n ,10.00\n", out_file)
