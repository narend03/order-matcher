"""
Background worker for processing orders asynchronously.
"""
import asyncio
import uuid
import time
import logging
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.models import Job, Order, OrderLine, JobStatusEnum
from app.matching import match_order_line
from app.db import AsyncSessionLocal
from app.logger import get_logger
from app.metrics import record_job_started, record_job_completed, record_match

logger = get_logger(__name__)


async def process_order_job(job_id: str, order_id: int):
    """
    Process an order job: match all order lines to products.
    Updates job status throughout the lifecycle.
    """
    start_time = time.time()
    record_job_started()
    
    async with AsyncSessionLocal() as session:
        try:
            # Get job and order
            job_stmt = select(Job).where(Job.id == job_id)
            job_result = await session.execute(job_stmt)
            job = job_result.scalar_one_or_none()
            
            if not job:
                logger.error(
                    "Job not found",
                    extra={
                        "job_id": job_id,
                        "order_id": order_id,
                        "event": "job_not_found"
                    }
                )
                record_job_completed("failed", time.time() - start_time)
                return
            
            # Update status to running
            job.status = JobStatusEnum.running
            job.started_at = datetime.utcnow()
            await session.commit()
            
            logger.info(
                "Job started processing",
                extra={
                    "job_id": job_id,
                    "order_id": order_id,
                    "event": "job_started"
                }
            )
            
            # Get order with lines (eager load relationship)
            order_stmt = select(Order).options(selectinload(Order.order_lines)).where(Order.id == order_id)
            order_result = await session.execute(order_stmt)
            order = order_result.scalar_one_or_none()
            
            if not order:
                raise ValueError(f"Order {order_id} not found")
            
            # Process each order line
            for order_line in order.order_lines:
                original = order_line.original
                
                # Extract matching fields
                sku = original.get("sku")
                upc = original.get("upc")
                name = original.get("name")
                
                # Try to match
                matched = await match_order_line(
                    session=session,
                    sku=sku,
                    upc=upc,
                    name=name
                )
                
                # Update order line with match result
                order_line.matched = matched
                await session.commit()
                
                if matched:
                    record_match(matched['match_strategy'], matched=True)
                    logger.info(
                        "Order line matched",
                        extra={
                            "job_id": job_id,
                            "order_id": order_id,
                            "line_id": order_line.id,
                            "event": "line_matched",
                            "match_strategy": matched['match_strategy'],
                            "confidence": matched['confidence']
                        }
                    )
                else:
                    record_match("none", matched=False)
                    logger.info(
                        "Order line unmatched",
                        extra={
                            "job_id": job_id,
                            "order_id": order_id,
                            "line_id": order_line.id,
                            "event": "line_unmatched"
                        }
                    )
            
            # Mark job as succeeded
            job.status = JobStatusEnum.succeeded
            job.finished_at = datetime.utcnow()
            latency = time.time() - start_time
            await session.commit()
            
            record_job_completed("succeeded", latency)
            logger.info(
                "Job completed successfully",
                extra={
                    "job_id": job_id,
                    "order_id": order_id,
                    "event": "job_succeeded",
                    "latency_ms": latency * 1000
                }
            )
            
        except Exception as e:
            latency = time.time() - start_time
            record_job_completed("failed", latency)
            
            logger.error(
                "Job failed",
                extra={
                    "job_id": job_id,
                    "order_id": order_id,
                    "event": "job_failed",
                    "error": str(e),
                    "latency_ms": latency * 1000
                },
                exc_info=True
            )
            
            # Update job status to failed (use new session since original may be closed)
            try:
                async with AsyncSessionLocal() as error_session:
                    job_stmt = select(Job).where(Job.id == job_id)
                    job_result = await error_session.execute(job_stmt)
                    job = job_result.scalar_one_or_none()
                    
                    if job:
                        job.status = JobStatusEnum.failed
                        job.finished_at = datetime.utcnow()
                        job.error = str(e)
                        await error_session.commit()
            except Exception as update_error:
                logger.error(
                    "Failed to update job status",
                    extra={
                        "job_id": job_id,
                        "order_id": order_id,
                        "event": "status_update_failed",
                        "error": str(update_error)
                    },
                    exc_info=True
                )


async def enqueue_job(job_id: str, order_id: int):
    """
    Enqueue a job to be processed in the background.
    For now, we'll use asyncio.create_task for simple async processing.
    In production, you might use Celery, RQ, or a proper task queue.
    """
    # Create background task - this will run in the same event loop
    task = asyncio.create_task(process_order_job(job_id, order_id))
    # Don't await, let it run in background
    logger.info(
        "Job enqueued",
        extra={
            "job_id": job_id,
            "order_id": order_id,
            "event": "job_queued"
        }
    )

