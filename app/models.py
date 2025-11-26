from sqlalchemy import (
    Column, String, Integer, Float, DateTime, ForeignKey, Text, JSON, Enum, UniqueConstraint
)
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.sql import func
import enum

Base = declarative_base()

# --- ENUMS ---
class JobStatusEnum(str, enum.Enum):
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"

# --- MODELS ---
class Product(Base):
    __tablename__ = "products"
    sku = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    upc = Column(String, unique=True, nullable=False)

class Order(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True, autoincrement=True)
    client_order_id = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    order_lines = relationship("OrderLine", back_populates="order")
    job = relationship("Job", back_populates="order", uselist=False)

class OrderLine(Base):
    __tablename__ = "order_lines"
    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    original = Column(JSON, nullable=False)  # e.g. {'sku':..., 'upc':..., 'name':..., 'qty':...}
    matched = Column(JSON, nullable=True)    # dict or null
    order = relationship("Order", back_populates="order_lines")

class Job(Base):
    __tablename__ = "jobs"
    id = Column(String, primary_key=True)  # Use UUID or some unique token
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False, unique=True)
    status = Column(Enum(JobStatusEnum), default=JobStatusEnum.queued, nullable=False)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    error = Column(Text, nullable=True)
    order = relationship("Order", back_populates="job")

class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"
    id = Column(Integer, primary_key=True, autoincrement=True)
    idempotency_key = Column(String, nullable=False)
    request_hash = Column(String, nullable=False)
    job_id = Column(String, ForeignKey("jobs.id"), nullable=False)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    __table_args__ = (UniqueConstraint("idempotency_key", "request_hash", name="uq_idemkey_reqhash"),)
