from typing import Protocol

from app.domain.credit_review.entities import Customer


class CustomerRepository(Protocol):
    async def get_by_id(self, customer_id: str) -> Customer | None:
        ...

    async def search(self, query: str) -> list[Customer]:
        ...
