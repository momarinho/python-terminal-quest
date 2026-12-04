from decimal import Decimal
from typing import Protocol

from domain import Receipt


class PaymentGatewayPort(Protocol):
    def charge(self, account_id: str, total: Decimal, secret: str) -> str: ...


class ReceiptRepoPort(Protocol):
    def save(self, receipt: Receipt) -> None: ...
    def get(self, receipt_id: str) -> Receipt | None: ...
