"""
Service for handling catalog uploads and product management.
"""
import csv
import io
from typing import List, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models import Product


async def upload_catalog_from_csv(
    session: AsyncSession,
    csv_content: str
) -> Tuple[int, int, int]:
    """
    Parse CSV content and insert products into database.
    Expected headers: sku, name, upc
    
    Returns: (rows_processed, rows_inserted, rows_skipped)
    """
    rows_processed = 0
    rows_inserted = 0
    rows_skipped = 0
    
    # Parse CSV
    reader = csv.DictReader(io.StringIO(csv_content))
    
    # Validate headers
    expected_headers = {"sku", "name", "upc"}
    if not expected_headers.issubset(set(reader.fieldnames or [])):
        raise ValueError(
            f"CSV must have headers: sku, name, upc. Found: {reader.fieldnames}"
        )
    
    # Process each row
    for row in reader:
        rows_processed += 1
        
        # Skip empty rows
        if not row.get("sku") or not row.get("name") or not row.get("upc"):
            rows_skipped += 1
            continue
        
        sku = row["sku"].strip()
        name = row["name"].strip()
        upc = row["upc"].strip()
        
        # Check if product already exists
        stmt = select(Product).where(Product.sku == sku)
        result = await session.execute(stmt)
        existing = result.scalar_one_or_none()
        
        if existing:
            # Update existing product (or skip if you prefer)
            existing.name = name
            existing.upc = upc
            rows_skipped += 1  # Count as skipped since we're updating, not inserting
        else:
            # Insert new product
            product = Product(sku=sku, name=name, upc=upc)
            session.add(product)
            rows_inserted += 1
    
    await session.commit()
    
    return rows_processed, rows_inserted, rows_skipped

