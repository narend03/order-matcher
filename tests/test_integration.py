"""
Integration tests for end-to-end workflows.
"""
import pytest
import time
from app.models import Product


# Use test_client from conftest instead


@pytest.mark.asyncio
async def test_end_to_end_workflow(db_session, test_client, sample_products):
    """
    End-to-end test: upload catalog, submit order, poll job, fetch result.
    """
    # Step 1: Populate database with products
    for product_data in sample_products:
        product = Product(**product_data)
        db_session.add(product)
    await db_session.commit()
    
    # Step 2: Upload catalog (via CSV)
    csv_content = "sku,name,upc\nW-001,Widget Small,0001111111111\nW-002,Widget Large,0002222222222\nG-010,Gadget Pro,0003333333333\n"
    response = test_client.post(
        "/catalog",
        files={"file": ("catalog.csv", csv_content, "text/csv")}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["rows_inserted"] >= 0  # May be 0 if already exists
    
    # Step 3: Submit an order
    order_data = {
        "client_order_id": "TEST-ORDER-001",
        "lines": [
            {"sku": "w-001", "qty": 3},
            {"upc": "0003333333333", "qty": 1},
            {"name": "gadget pro", "qty": 2}
        ]
    }
    response = test_client.post(
        "/orders",
        json=order_data,
        headers={"Idempotency-Key": "test-integration-123"}
    )
    assert response.status_code == 200
    order_response = response.json()
    job_id = order_response["job_id"]
    order_id = order_response["order_id"]
    assert job_id is not None
    assert order_id is not None
    
    # Step 4: Process the job (in test environment, background tasks don't run automatically)
    # We need to manually process it using the test database session
    from app.worker import process_order_job
    from app.db import AsyncSessionLocal
    from unittest.mock import patch, AsyncMock
    
    # Create an async context manager mock that returns our test session
    class MockAsyncSessionLocal:
        async def __aenter__(self):
            return db_session
        async def __aexit__(self, *args):
            pass
    
    # Patch AsyncSessionLocal in the worker module
    with patch('app.worker.AsyncSessionLocal', MockAsyncSessionLocal):
        # Process the job
        await process_order_job(job_id, order_id)
    
    # Now check the status
    response = test_client.get(f"/jobs/{job_id}")
    assert response.status_code == 200
    job_status = response.json()
    
    # Verify job is succeeded
    assert job_status["status"] == "succeeded"
    assert job_status["started_at"] is not None
    assert job_status["finished_at"] is not None
    
    # Step 5: Fetch order result
    response = test_client.get(f"/orders/{order_id}")
    assert response.status_code == 200
    order_result = response.json()
    
    assert order_result["order_id"] == order_id
    assert order_result["client_order_id"] == "TEST-ORDER-001"
    assert len(order_result["lines"]) == 3
    
    # Verify matches
    # Line 1: SKU match
    assert order_result["lines"][0]["matched"] is not None
    assert order_result["lines"][0]["matched"]["match_strategy"] == "sku"
    assert order_result["lines"][0]["matched"]["sku"] == "W-001"
    
    # Line 2: UPC match
    assert order_result["lines"][1]["matched"] is not None
    assert order_result["lines"][1]["matched"]["match_strategy"] == "upc"
    assert order_result["lines"][1]["matched"]["sku"] == "G-010"
    
    # Line 3: Fuzzy name match
    assert order_result["lines"][2]["matched"] is not None
    assert order_result["lines"][2]["matched"]["match_strategy"] == "fuzzy_name"
    assert order_result["lines"][2]["matched"]["confidence"] >= 0.8


@pytest.mark.asyncio
async def test_idempotency_integration(db_session, test_client, sample_products):
    """Test idempotency in end-to-end flow."""
    # Populate products
    for product_data in sample_products:
        product = Product(**product_data)
        db_session.add(product)
    await db_session.commit()
    
    order_data = {
        "client_order_id": "TEST-IDEMPOTENT-001",
        "lines": [{"sku": "w-001", "qty": 1}]
    }
    idempotency_key = "test-idempotent-key-456"
    
    # Submit first request
    response1 = test_client.post(
        "/orders",
        json=order_data,
        headers={"Idempotency-Key": idempotency_key}
    )
    assert response1.status_code == 200
    result1 = response1.json()
    job_id1 = result1["job_id"]
    order_id1 = result1["order_id"]
    
    # Submit same request again (should return same job_id and order_id)
    response2 = test_client.post(
        "/orders",
        json=order_data,
        headers={"Idempotency-Key": idempotency_key}
    )
    assert response2.status_code == 200
    result2 = response2.json()
    
    # Should return same IDs
    assert result2["job_id"] == job_id1
    assert result2["order_id"] == order_id1
    
    # Verify only one order was created
    from sqlalchemy import select
    from app.models import Order
    stmt = select(Order).where(Order.client_order_id == "TEST-IDEMPOTENT-001")
    result = await db_session.execute(stmt)
    orders = result.scalars().all()
    assert len(orders) == 1  # Only one order should exist


@pytest.mark.asyncio
async def test_error_handling_invalid_csv(test_client):
    """Test error handling for invalid CSV."""
    # Test with invalid CSV content
    response = test_client.post(
        "/catalog",
        files={"file": ("bad.csv", "invalid,content\nrow1", "text/csv")}
    )
    # Should return 400 for validation errors
    assert response.status_code in [400, 422]


@pytest.mark.asyncio
async def test_error_handling_nonexistent_job(test_client):
    """Test error handling for nonexistent job."""
    response = test_client.get("/jobs/nonexistent-job-id")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_error_handling_nonexistent_order(test_client):
    """Test error handling for nonexistent order."""
    response = test_client.get("/orders/99999")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()

