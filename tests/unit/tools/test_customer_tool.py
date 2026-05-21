import pytest

from app.adapters.fake.fake_customer_repo import FakeCustomerRepository
from app.domain.credit_review.entities import Customer
from app.tools.customer_tool import CustomerLookupTool


class FakeAuditLogger:
    async def log_event(self, *args, **kwargs):
        pass


@pytest.fixture
def fake_repo():
    repo = FakeCustomerRepository()
    customer = Customer(
        customer_id="C123",
        name="Test User",
        monthly_income=5000,
        current_debt=1000,
        credit_history_months=12,
        missed_payments_last_12m=0,
        status="active",
    )
    repo.add(customer)
    return repo


@pytest.fixture
def fake_audit():
    return FakeAuditLogger()


@pytest.fixture
def customer_tool(fake_repo, fake_audit):
    return CustomerLookupTool(customer_repo=fake_repo, audit=fake_audit)


@pytest.mark.asyncio
async def test_customer_lookup_tool_found(customer_tool):
    result = await customer_tool._arun(customer_id="C123")
    assert isinstance(result, dict)
    assert result["customer_id"] == "C123"


@pytest.mark.asyncio
async def test_customer_lookup_tool_not_found(customer_tool):
    result = await customer_tool._arun(customer_id="UNKNOWN")
    assert result == "CUSTOMER_NOT_FOUND"
