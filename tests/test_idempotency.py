"""
Unit tests for idempotency functionality.
"""
import pytest
from app.models import Order, Job, IdempotencyKey, JobStatusEnum
from app.utils import generate_request_hash, generate_job_id


@pytest.mark.asyncio
async def test_idempotency_key_creation(db_session):
    """Test creating an idempotency key record."""
    job_id = generate_job_id()
    order_id = 1
    idempotency_key = "test-key-123"
    request_hash = "abc123hash"
    
    idem_key = IdempotencyKey(
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        job_id=job_id,
        order_id=order_id
    )
    db_session.add(idem_key)
    await db_session.commit()
    
    # Verify it was saved
    from sqlalchemy import select
    stmt = select(IdempotencyKey).where(
        IdempotencyKey.idempotency_key == idempotency_key
    )
    result = await db_session.execute(stmt)
    saved = result.scalar_one_or_none()
    
    assert saved is not None
    assert saved.job_id == job_id
    assert saved.order_id == order_id
    assert saved.request_hash == request_hash


@pytest.mark.asyncio
async def test_request_hash_generation():
    """Test that request hash is consistent for same input."""
    request1 = {"client_order_id": "A-10001", "lines": [{"sku": "W-001", "qty": 1}]}
    request2 = {"client_order_id": "A-10001", "lines": [{"sku": "W-001", "qty": 1}]}
    request3 = {"client_order_id": "A-10002", "lines": [{"sku": "W-001", "qty": 1}]}
    
    hash1 = generate_request_hash(request1)
    hash2 = generate_request_hash(request2)
    hash3 = generate_request_hash(request3)
    
    # Same request should produce same hash
    assert hash1 == hash2
    
    # Different request should produce different hash
    assert hash1 != hash3


@pytest.mark.asyncio
async def test_request_hash_order_independent():
    """Test that request hash is independent of key order."""
    request1 = {"client_order_id": "A-10001", "lines": [{"sku": "W-001", "qty": 1}]}
    request2 = {"lines": [{"sku": "W-001", "qty": 1}], "client_order_id": "A-10001"}
    
    hash1 = generate_request_hash(request1)
    hash2 = generate_request_hash(request2)
    
    # Should produce same hash regardless of key order (due to sort_keys=True)
    assert hash1 == hash2


@pytest.mark.asyncio
async def test_unique_constraint_on_idempotency_key(db_session):
    """Test that unique constraint works on idempotency_key + request_hash."""
    job_id1 = generate_job_id()
    job_id2 = generate_job_id()
    idempotency_key = "test-key-123"
    request_hash = "abc123hash"
    
    # Create first record
    idem_key1 = IdempotencyKey(
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        job_id=job_id1,
        order_id=1
    )
    db_session.add(idem_key1)
    await db_session.commit()
    
    # Try to create duplicate (should fail)
    idem_key2 = IdempotencyKey(
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        job_id=job_id2,
        order_id=2
    )
    db_session.add(idem_key2)
    
    # Should raise IntegrityError
    from sqlalchemy.exc import IntegrityError
    with pytest.raises(IntegrityError):
        await db_session.commit()


@pytest.mark.asyncio
async def test_different_request_hash_allowed_same_key(db_session):
    """Test that same idempotency key with different request hash is allowed."""
    job_id1 = generate_job_id()
    job_id2 = generate_job_id()
    idempotency_key = "test-key-123"
    
    # Create first record
    idem_key1 = IdempotencyKey(
        idempotency_key=idempotency_key,
        request_hash="hash1",
        job_id=job_id1,
        order_id=1
    )
    db_session.add(idem_key1)
    await db_session.commit()
    
    # Create second record with different hash (should succeed)
    idem_key2 = IdempotencyKey(
        idempotency_key=idempotency_key,
        request_hash="hash2",
        job_id=job_id2,
        order_id=2
    )
    db_session.add(idem_key2)
    await db_session.commit()  # Should not raise error
    
    # Verify both exist
    from sqlalchemy import select
    stmt = select(IdempotencyKey).where(
        IdempotencyKey.idempotency_key == idempotency_key
    )
    result = await db_session.execute(stmt)
    records = result.scalars().all()
    
    assert len(records) == 2

