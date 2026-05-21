import asyncio

from sqlalchemy import select

from app.adapters.db.models import Base, CustomerModel
from app.infrastructure.db import async_session_maker, engine


async def seed_customers():
    print("Starting database seeding...")
    # Ensure tables are created (just in case they aren't initialized yet in the target env)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session_maker() as session:
        async with session.begin():
            # Define seed customers
            customers = [
                CustomerModel(
                    customer_id="C001",
                    name="Alice Johnson (Low Risk)",
                    monthly_income=10000,
                    current_debt=2000,  # debt_ratio = 0.2
                    credit_history_months=48,
                    missed_payments_last_12m=0,
                    status="active",
                ),
                CustomerModel(
                    customer_id="C002",
                    name="Bob Smith (Medium Risk)",
                    monthly_income=6000,
                    current_debt=3000,  # debt_ratio = 0.5
                    credit_history_months=24,
                    missed_payments_last_12m=1,
                    status="active",
                ),
                CustomerModel(
                    customer_id="C003",
                    name="Charlie Brown (High Risk)",
                    monthly_income=4000,
                    current_debt=3400,  # debt_ratio = 0.85
                    credit_history_months=12,
                    missed_payments_last_12m=2,
                    status="active",
                ),
                CustomerModel(
                    customer_id="C004",
                    name="Diana Prince (Blocked Customer)",
                    monthly_income=8000,
                    current_debt=1000,
                    credit_history_months=36,
                    missed_payments_last_12m=0,
                    status="blocked",
                ),
            ]

            for customer in customers:
                # Check if customer already exists
                stmt = select(CustomerModel).where(
                    CustomerModel.customer_id == customer.customer_id
                )
                result = await session.execute(stmt)
                existing = result.scalar_one_or_none()
                if existing:
                    print(
                        f"Customer {customer.customer_id} already exists, updating..."
                    )
                    existing.name = customer.name
                    existing.monthly_income = customer.monthly_income
                    existing.current_debt = customer.current_debt
                    existing.credit_history_months = customer.credit_history_months
                    existing.missed_payments_last_12m = (
                        customer.missed_payments_last_12m
                    )
                    existing.status = customer.status
                else:
                    print(f"Inserting customer {customer.customer_id}...")
                    session.add(customer)

    print("Database seeding completed successfully.")


if __name__ == "__main__":
    asyncio.run(seed_customers())
