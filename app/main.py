from fastapi import FastAPI, UploadFile, File, HTTPException, Header, Depends, Request
from fastapi.responses import JSONResponse
from app.db import engine, AsyncSessionLocal
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import IntegrityError
import logging
import uuid
from typing import Optional

from app.models import Product, Order, OrderLine, Job, IdempotencyKey, JobStatusEnum
from app.schemas import (
    CatalogUploadResponse,
    OrderSubmissionRequest,
    OrderSubmissionResponse,
    JobStatusResponse,
    OrderResultResponse,
    OrderLineResult,
    MatchedProduct
)
from app.catalog_service import upload_catalog_from_csv
from app.worker import enqueue_job
from app.utils import generate_request_hash, generate_job_id
from app.logger import setup_logging, get_logger
from app.metrics import get_metrics_summary

# Setup structured logging
setup_logging()
logger = get_logger(__name__)

app = FastAPI(title="Order Normalizer & Matcher")


@app.middleware("http")
async def add_correlation_id(request: Request, call_next):
    """Add correlation ID to all requests for tracing."""
    correlation_id = str(uuid.uuid4())
    request.state.correlation_id = correlation_id
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = correlation_id
    return response


@app.on_event("startup")
async def startup_event():
    logger.info(
        "App startup",
        extra={"event": "app_startup"}
    )
    # Here we could check DB connection
    async with engine.begin() as conn:
        await conn.run_sync(lambda _: None)
    logger.info(
        "DB connection successful",
        extra={"event": "db_connected"}
    )

@app.get("/health")
async def health():
    return {"status": "ok"}


# --- Dependency for DB Session ---
async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


# --- Catalog Endpoint ---
@app.post("/catalog", response_model=CatalogUploadResponse)
async def upload_catalog(
    request: Request,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db)
):
    """
    Upload a CSV file with product catalog.
    Expected headers: sku, name, upc
    """
    correlation_id = request.state.correlation_id
    
    if not file.filename.endswith('.csv'):
        logger.warning(
            "Invalid file type for catalog upload",
            extra={
                "correlation_id": correlation_id,
                "event": "catalog_upload_rejected",
                "filename": file.filename
            }
        )
        raise HTTPException(status_code=400, detail="File must be a CSV")
    
    try:
        # Read file content
        content = await file.read()
        csv_content = content.decode('utf-8')
        
        # Upload to database
        rows_processed, rows_inserted, rows_skipped = await upload_catalog_from_csv(
            db, csv_content
        )
        
        logger.info(
            "Catalog uploaded successfully",
            extra={
                "correlation_id": correlation_id,
                "event": "catalog_uploaded",
                "rows_processed": rows_processed,
                "rows_inserted": rows_inserted,
                "rows_skipped": rows_skipped
            }
        )
        
        return CatalogUploadResponse(
            message="Catalog uploaded successfully",
            rows_processed=rows_processed,
            rows_inserted=rows_inserted,
            rows_skipped=rows_skipped
        )
    
    except ValueError as e:
        logger.warning(
            "Catalog upload validation error",
            extra={
                "correlation_id": correlation_id,
                "event": "catalog_upload_validation_error",
                "error": str(e)
            }
        )
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(
            "Error uploading catalog",
            extra={
                "correlation_id": correlation_id,
                "event": "catalog_upload_error",
                "error": str(e)
            },
            exc_info=True
        )
        raise HTTPException(status_code=500, detail="Internal server error")


# --- Order Submission Endpoint ---
@app.post("/orders", response_model=OrderSubmissionResponse)
async def submit_order(
    request: Request,
    order_request: OrderSubmissionRequest,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    db: AsyncSession = Depends(get_db)
):
    """
    Submit an order for processing.
    Requires Idempotency-Key header for idempotent requests.
    """
    correlation_id = request.state.correlation_id
    
    # Generate request hash for idempotency
    request_body = order_request.model_dump()
    request_hash = generate_request_hash(request_body)
    
    # Check idempotency if key provided
    if idempotency_key:
        stmt = select(IdempotencyKey).where(
            IdempotencyKey.idempotency_key == idempotency_key,
            IdempotencyKey.request_hash == request_hash
        )
        result = await db.execute(stmt)
        existing = result.scalar_one_or_none()
        
        if existing:
            logger.info(
                "Idempotent request detected",
                extra={
                    "correlation_id": correlation_id,
                    "event": "idempotent_request",
                    "idempotency_key": idempotency_key,
                    "job_id": existing.job_id,
                    "order_id": existing.order_id
                }
            )
            return OrderSubmissionResponse(
                job_id=existing.job_id,
                order_id=existing.order_id
            )
    
    try:
        # Create order
        order = Order(client_order_id=order_request.client_order_id)
        db.add(order)
        await db.flush()  # Get order.id
        
        # Create order lines
        for line_input in order_request.lines:
            order_line = OrderLine(
                order_id=order.id,
                original={
                    "sku": line_input.sku,
                    "upc": line_input.upc,
                    "name": line_input.name,
                    "qty": line_input.qty
                }
            )
            db.add(order_line)
        
        # Create job
        job_id = generate_job_id()
        job = Job(
            id=job_id,
            order_id=order.id,
            status=JobStatusEnum.queued
        )
        db.add(job)
        
        # Store idempotency key if provided
        if idempotency_key:
            idem_key = IdempotencyKey(
                idempotency_key=idempotency_key,
                request_hash=request_hash,
                job_id=job_id,
                order_id=order.id
            )
            db.add(idem_key)
        
        await db.commit()
        
        logger.info(
            "Order created",
            extra={
                "correlation_id": correlation_id,
                "event": "order_created",
                "order_id": order.id,
                "job_id": job_id,
                "client_order_id": order_request.client_order_id,
                "lines_count": len(order_request.lines)
            }
        )
        
        # Enqueue background job
        await enqueue_job(job_id, order.id)
        
        return OrderSubmissionResponse(
            job_id=job_id,
            order_id=order.id
        )
    
    except IntegrityError as e:
        await db.rollback()
        logger.warning(
            "Order creation integrity error",
            extra={
                "correlation_id": correlation_id,
                "event": "order_creation_integrity_error",
                "error": str(e),
                "client_order_id": order_request.client_order_id
            }
        )
        raise HTTPException(
            status_code=409,
            detail="Order with this client_order_id already exists"
        )
    except Exception as e:
        await db.rollback()
        logger.error(
            "Error creating order",
            extra={
                "correlation_id": correlation_id,
                "event": "order_creation_error",
                "error": str(e)
            },
            exc_info=True
        )
        raise HTTPException(status_code=500, detail="Internal server error")


# --- Job Status Endpoint ---
@app.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(
    job_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Get the status of a job.
    """
    stmt = select(Job).where(Job.id == job_id)
    result = await db.execute(stmt)
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    return JobStatusResponse(
        status=job.status,
        started_at=job.started_at,
        finished_at=job.finished_at,
        error=job.error
    )


# --- Order Result Endpoint ---
@app.get("/orders/{order_id}", response_model=OrderResultResponse)
async def get_order_result(
    order_id: int,
    db: AsyncSession = Depends(get_db)
):
    """
    Get the normalized order with matched products.
    """
    # Eagerly load order_lines relationship to avoid lazy loading issues
    stmt = select(Order).options(selectinload(Order.order_lines)).where(Order.id == order_id)
    result = await db.execute(stmt)
    order = result.scalar_one_or_none()
    
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Build response
    lines = []
    for order_line in order.order_lines:
        line_result = OrderLineResult(original=order_line.original)
        
        if order_line.matched:
            line_result.matched = MatchedProduct(**order_line.matched)
        
        lines.append(line_result)
    
    return OrderResultResponse(
        order_id=order.id,
        client_order_id=order.client_order_id,
        lines=lines
    )


# --- Metrics Endpoint ---
@app.get("/metrics")
async def get_metrics():
    """
    Get application metrics including job counts, match rates, and latency statistics.
    """
    try:
        metrics = get_metrics_summary()
        return metrics
    except Exception as e:
        logger.error(
            "Error getting metrics",
            extra={"event": "metrics_error", "error": str(e)},
            exc_info=True
        )
        raise HTTPException(status_code=500, detail=f"Error retrieving metrics: {str(e)}")
