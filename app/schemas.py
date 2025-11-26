from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from app.models import JobStatusEnum


# --- Catalog Schemas ---
class CatalogUploadResponse(BaseModel):
    message: str
    rows_processed: int
    rows_inserted: int
    rows_skipped: int


# --- Order Submission Schemas ---
class OrderLineInput(BaseModel):
    sku: Optional[str] = None
    upc: Optional[str] = None
    name: Optional[str] = None
    qty: int = Field(..., gt=0)

    class Config:
        json_schema_extra = {
            "example": {
                "sku": "W-001",
                "qty": 3
            }
        }


class OrderSubmissionRequest(BaseModel):
    client_order_id: str
    lines: List[OrderLineInput] = Field(..., min_items=1)

    class Config:
        json_schema_extra = {
            "example": {
                "client_order_id": "A-10001",
                "lines": [
                    {"sku": "w-001", "qty": 3},
                    {"upc": "0003333333333", "qty": 1}
                ]
            }
        }


class OrderSubmissionResponse(BaseModel):
    job_id: str
    order_id: int


# --- Job Status Schemas ---
class JobStatusResponse(BaseModel):
    status: JobStatusEnum
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    error: Optional[str] = None


# --- Order Result Schemas ---
class MatchedProduct(BaseModel):
    sku: str
    name: str
    upc: str
    confidence: float
    match_strategy: str


class OrderLineResult(BaseModel):
    original: Dict[str, Any]
    matched: Optional[MatchedProduct] = None


class OrderResultResponse(BaseModel):
    order_id: int
    client_order_id: str
    lines: List[OrderLineResult]

