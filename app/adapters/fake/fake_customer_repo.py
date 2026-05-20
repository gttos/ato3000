from app.domain.credit_review.entities import Customer
from app.ports.customer_repository import CustomerRepository


class FakeCustomerRepository(CustomerRepository):
    def __init__(self):
        self._customers = {}

    async def get_by_id(self, customer_id: str) -> Customer | None:
        return self._customers.get(customer_id)

    async def search(self, query: str) -> list[Customer]:
        return [c for c in self._customers.values() if query.lower() in c.name.lower()]

    def add(self, customer: Customer) -> None:
        self._customers[customer.customer_id] = customer
