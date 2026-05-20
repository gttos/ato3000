from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import CustomerModel
from app.domain.credit_review.entities import Customer
from app.ports.customer_repository import CustomerRepository


class PostgreSQLCustomerRepository(CustomerRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_by_id(self, customer_id: str) -> Customer | None:
        stmt = select(CustomerModel).where(CustomerModel.customer_id == customer_id)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        if not model:
            return None
        return self._to_domain(model)

    async def search(self, query: str) -> list[Customer]:
        stmt = select(CustomerModel).where(CustomerModel.name.ilike(f"%{query}%"))
        result = await self._session.execute(stmt)
        models = result.scalars().all()
        return [self._to_domain(m) for m in models]

    def _to_domain(self, model: CustomerModel) -> Customer:
        return Customer(
            customer_id=model.customer_id,
            name=model.name,
            monthly_income=float(model.monthly_income),
            current_debt=float(model.current_debt),
            credit_history_months=model.credit_history_months,
            missed_payments_last_12m=model.missed_payments_last_12m,
            status=model.status,  # type: ignore
        )

    def _to_model(self, customer: Customer) -> CustomerModel:
        return CustomerModel(
            customer_id=customer.customer_id,
            name=customer.name,
            monthly_income=int(customer.monthly_income),
            current_debt=int(customer.current_debt),
            credit_history_months=customer.credit_history_months,
            missed_payments_last_12m=customer.missed_payments_last_12m,
            status=customer.status,
        )
