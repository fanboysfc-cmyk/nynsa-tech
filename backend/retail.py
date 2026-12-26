from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class SaleItem:
    variant_id: str
    quantity: int
    unit_price: float


class RetailStoreAdapter(ABC):
    @abstractmethod
    def complete_sale(self, business_id: str, idempotency_key: str, items: list[SaleItem]) -> dict:
        raise NotImplementedError


class UnverifiedLegacyRetailAdapter(RetailStoreAdapter):
    """Boundary for the inaccessible legacy RetailOS database."""

    def complete_sale(self, business_id: str, idempotency_key: str, items: list[SaleItem]) -> dict:
        raise NotImplementedError(
            "Legacy RetailOS integration awaiting live schema verification"
        )
