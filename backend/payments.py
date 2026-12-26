from dataclasses import dataclass
from enum import Enum


class PaymentState(str, Enum):
    PENDING = "PENDING"
    SUCCESSFUL = "SUCCESSFUL"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"
    REVERSED = "REVERSED"


@dataclass(frozen=True)
class TestPaymentProviderEvent:
    invoice_id: str
    amount_minor: int
    currency: str
    state: PaymentState


class PaymentProviderInterface:
    def verify_event(self, event: TestPaymentProviderEvent) -> bool:
        raise NotImplementedError
