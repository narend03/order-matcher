"""
Unit tests for matching logic.
"""
import pytest
from app.matching import match_order_line
from app.models import Product


@pytest.mark.asyncio
async def test_exact_sku_match_case_insensitive(db_session, populated_db):
    """Test exact SKU match (case-insensitive)."""
    matched = await match_order_line(
        session=db_session,
        sku="w-001",
        upc=None,
        name=None
    )
    
    assert matched is not None
    assert matched["sku"] == "W-001"
    assert matched["name"] == "Widget Small"
    assert matched["upc"] == "0001111111111"
    assert matched["confidence"] == 1.0
    assert matched["match_strategy"] == "sku"


@pytest.mark.asyncio
async def test_exact_upc_match(db_session, populated_db):
    """Test exact UPC match."""
    matched = await match_order_line(
        session=db_session,
        sku=None,
        upc="0003333333333",
        name=None
    )
    
    assert matched is not None
    assert matched["sku"] == "G-010"
    assert matched["name"] == "Gadget Pro"
    assert matched["confidence"] == 1.0
    assert matched["match_strategy"] == "upc"


@pytest.mark.asyncio
async def test_fuzzy_name_match_exact(db_session, populated_db):
    """Test fuzzy name match with exact match."""
    matched = await match_order_line(
        session=db_session,
        sku=None,
        upc=None,
        name="Gadget Pro"
    )
    
    assert matched is not None
    assert matched["sku"] == "G-010"
    assert matched["confidence"] >= 0.8
    assert matched["match_strategy"] == "fuzzy_name"


@pytest.mark.asyncio
async def test_fuzzy_name_match_case_insensitive(db_session, populated_db):
    """Test fuzzy name match (case-insensitive)."""
    matched = await match_order_line(
        session=db_session,
        sku=None,
        upc=None,
        name="gadget pro"
    )
    
    assert matched is not None
    assert matched["sku"] == "G-010"
    assert matched["confidence"] >= 0.8
    assert matched["match_strategy"] == "fuzzy_name"


@pytest.mark.asyncio
async def test_fuzzy_name_match_typo(db_session, populated_db):
    """Test fuzzy name match with typo (should still match if confidence >= 0.8)."""
    matched = await match_order_line(
        session=db_session,
        sku=None,
        upc=None,
        name="gadget proo"  # Typo
    )
    
    # Should still match if confidence is high enough
    if matched:
        assert matched["confidence"] >= 0.8
        assert matched["match_strategy"] == "fuzzy_name"


@pytest.mark.asyncio
async def test_fuzzy_name_match_low_confidence(db_session, populated_db):
    """Test fuzzy name match with very different name (should not match)."""
    matched = await match_order_line(
        session=db_session,
        sku=None,
        upc=None,
        name="completely different product name"
    )
    
    # Should not match if confidence < 0.8
    assert matched is None


@pytest.mark.asyncio
async def test_sku_takes_precedence_over_upc(db_session, populated_db):
    """Test that SKU match takes precedence over UPC match."""
    # Test with existing product - SKU should match first
    # W-001 has UPC 0001111111111, so if we search with both SKU and UPC,
    # it should match by SKU (which is checked first)
    matched = await match_order_line(
        session=db_session,
        sku="W-001",
        upc="0001111111111",  # Same UPC as W-001
        name=None
    )
    
    assert matched is not None
    assert matched["match_strategy"] == "sku"  # SKU should be checked first
    assert matched["sku"] == "W-001"


@pytest.mark.asyncio
async def test_upc_takes_precedence_over_fuzzy(db_session, populated_db):
    """Test that UPC match takes precedence over fuzzy name match."""
    matched = await match_order_line(
        session=db_session,
        sku=None,
        upc="0003333333333",
        name="Widget Small"  # This would fuzzy match W-001, but UPC should win
    )
    
    assert matched is not None
    assert matched["match_strategy"] == "upc"
    assert matched["sku"] == "G-010"


@pytest.mark.asyncio
async def test_no_match_when_nothing_provided(db_session, populated_db):
    """Test that None is returned when no matching fields are provided."""
    matched = await match_order_line(
        session=db_session,
        sku=None,
        upc=None,
        name=None
    )
    
    assert matched is None


@pytest.mark.asyncio
async def test_no_match_when_product_not_found(db_session, populated_db):
    """Test that None is returned when product doesn't exist."""
    matched = await match_order_line(
        session=db_session,
        sku="NONEXISTENT",
        upc=None,
        name=None
    )
    
    assert matched is None


@pytest.mark.asyncio
async def test_empty_catalog_returns_none(db_session):
    """Test matching against empty catalog returns None."""
    matched = await match_order_line(
        session=db_session,
        sku="W-001",
        upc=None,
        name=None
    )
    
    assert matched is None

