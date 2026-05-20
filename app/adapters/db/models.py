from datetime import UTC, datetime

from sqlalchemy import JSON, Column, DateTime, Integer, String
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class WorkflowRunModel(Base):
    __tablename__ = "workflow_runs"

    run_id = Column(String, primary_key=True)
    correlation_id = Column(String, nullable=False)
    workflow_type = Column(String, nullable=False)
    status = Column(String, nullable=False)
    input = Column(JSON, nullable=False)
    result = Column(JSON, nullable=True)
    errors = Column(JSON, nullable=False, default=list)
    created_at = Column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
    completed_at = Column(DateTime(timezone=True), nullable=True)


class WorkflowEventModel(Base):
    __tablename__ = "workflow_events"

    event_id = Column(String, primary_key=True)
    run_id = Column(String, nullable=False)
    correlation_id = Column(String, nullable=False)
    workflow_type = Column(String, nullable=False)
    node = Column(String, nullable=True)
    event_type = Column(String, nullable=False)
    status = Column(String, nullable=True)
    timestamp = Column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    duration_ms = Column(Integer, nullable=True)
    metadata_ = Column("metadata", JSON, nullable=False, default=dict)


class CustomerModel(Base):
    __tablename__ = "customers"

    customer_id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    monthly_income = Column(Integer, nullable=False)
    current_debt = Column(Integer, nullable=False)
    credit_history_months = Column(Integer, nullable=False)
    missed_payments_last_12m = Column(Integer, nullable=False)
    status = Column(String, nullable=False)
