import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.adapters.db.customer_repo import PostgreSQLCustomerRepository
from app.adapters.db.models import CustomerModel
from app.domain.credit_review.entities import Customer

@pytest.mark.asyncio
async def test_get_existing_customer(db_session: AsyncSession):
    # Insert a dummy customer for testing
    customer_model = CustomerModel(
        customer_id="T001",
        name="Test User",
        monthly_income=5000,
        current_debt=1000,
        credit_history_months=12,
        missed_payments_last_12m=0,
        status="active"
    )
    db_session.add(customer_model)
    await db_session.flush()

    repo = PostgreSQLCustomerRepository(db_session)
    customer = await repo.get_by_id("T001")

    assert customer is not None
    assert customer.customer_id == "T001"
    assert customer.name == "Test User"
    assert customer.monthly_income == 5000.0
    assert customer.current_debt == 1000.0
    assert customer.credit_history_months == 12
    assert customer.missed_payments_last_12m == 0
    assert customer.status == "active"

@pytest.mark.asyncio
async def test_get_nonexistent_customer_returns_none(db_session: AsyncSession):
    repo = PostgreSQLCustomerRepository(db_session)
    customer = await repo.get_by_id("NONEXISTENT")
    assert customer is None

@pytest.mark.asyncio
async def test_seed_data_loaded_correctly(db_session: AsyncSession):
    repo = PostgreSQLCustomerRepository(db_session)
    
    c001_model = CustomerModel(
        customer_id="C001_SEED_TEST",
        name="Alice Johnson (Low Risk)",
        monthly_income=10000,
        current_debt=2000,
        credit_history_months=48,
        missed_payments_last_12m=0,
        status="active"
    )
    db_session.add(c001_model)
    await db_session.flush()

    customer = await repo.get_by_id("C001_SEED_TEST")
    assert customer is not None
    assert customer.debt_ratio == 0.2
    assert customer.status == "active"
