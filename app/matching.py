"""
Matching logic for order lines to products.
Tries: exact SKU match -> exact UPC match -> fuzzy name match
"""
from typing import Optional, Dict, Any
from rapidfuzz import fuzz
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models import Product


async def match_order_line(
    session: AsyncSession,
    sku: Optional[str] = None,
    upc: Optional[str] = None,
    name: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """
    Match an order line to a product using the following strategy:
    1. Try exact SKU match (case-insensitive)
    2. Try exact UPC match
    3. Try fuzzy name match (confidence >= 0.8)
    
    Returns dict with matched product info and strategy, or None if no match.
    """
    # Strategy 1: Exact SKU match (case-insensitive)
    if sku:
        stmt = select(Product).where(Product.sku.ilike(sku.strip()))
        result = await session.execute(stmt)
        product = result.scalar_one_or_none()
        if product:
            return {
                "sku": product.sku,
                "name": product.name,
                "upc": product.upc,
                "confidence": 1.0,
                "match_strategy": "sku"
            }
    
    # Strategy 2: Exact UPC match
    if upc:
        stmt = select(Product).where(Product.upc == upc.strip())
        result = await session.execute(stmt)
        product = result.scalar_one_or_none()
        if product:
            return {
                "sku": product.sku,
                "name": product.name,
                "upc": product.upc,
                "confidence": 1.0,
                "match_strategy": "upc"
            }
    
    # Strategy 3: Fuzzy name match (only if name provided)
    if name:
        # Get all products for fuzzy matching
        stmt = select(Product)
        result = await session.execute(stmt)
        products = result.scalars().all()
        
        best_match = None
        best_score = 0.0
        
        # Tokenize the input name for better matching
        name_normalized = name.strip().lower()
        
        for product in products:
            # Use token sort ratio for better matching on word order differences
            score = fuzz.token_sort_ratio(name_normalized, product.name.lower())
            
            if score > best_score:
                best_score = score
                best_match = product
        
        # Only accept if confidence >= 0.8 (80%)
        if best_match and best_score >= 80.0:
            return {
                "sku": best_match.sku,
                "name": best_match.name,
                "upc": best_match.upc,
                "confidence": best_score / 100.0,  # Convert to 0-1 scale
                "match_strategy": "fuzzy_name"
            }
    
    # No match found
    return None

